<?php

namespace App\Jobs;

use App\Enums\MediaType;
use App\Models\ActivityLog;
use App\Models\VerificationRequest;
use App\Notifications\VerificationFailed;
use App\Services\Ai\AiClient;
use App\Services\Ai\AiServiceException;
use App\Services\Verification\ResultRecorder;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Support\Facades\Log;
use Throwable;

class AnalyzeMediaJob implements ShouldQueue
{
    use Queueable;

    /**
     * إذا كانت خدمة التحليل متوقفة مؤقتًا (إعادة تشغيل، تحميل النماذج) لا نُفشل الطلب فورًا:
     * نعيد المحاولة 6 مرات على مدى ~18 دقيقة، فيكتمل التحليل تلقائيًا بمجرد عودة الخدمة.
     */
    public int $tries = 6;

    /** التحليل قد يطول للفيديو؛ ندع المهمة تعمل حتى 15 دقيقة. */
    public int $timeout = 900;

    public function __construct(public readonly int $verificationRequestId)
    {
        $this->onQueue(config('aimv.analysis_queue'));
    }

    public function backoff(): array
    {
        return [30, 60, 120, 300, 600];
    }

    public function handle(AiClient $ai, ResultRecorder $recorder): void
    {
        $request = VerificationRequest::with(['mediaFile', 'user'])->find($this->verificationRequestId);

        if (! $request || $request->status->isFinal()) {
            return;
        }

        $media = $request->mediaFile;

        $request->expireImageAnalysis();
        if ($request->status->isFinal()) {
            return;
        }

        if (! $media->existsOnDisk()) {
            $this->markFailed($request, 'file_missing');

            return;
        }

        // المرحلة 1: إرسال الملف (20%)
        $request->forceFill([
            'status'     => 'uploading',
            'progress'   => 20,
            'stage'      => 'sending',
            'started_at' => $request->started_at ?? now(),
            'attempts'   => $request->attempts + 1,
        ])->save();

        // المرحلة 2: قراءة بيانات المنشأ الرقمية (40%)
        $request->forceFill(['status' => 'analyzing', 'progress' => 40, 'stage' => 'provenance'])->save();

        try {
            // المرحلة 3: التحليل الفعلي بالنموذج (70%)
            $request->forceFill(['progress' => 70, 'stage' => 'analyzing'])->save();

            $analysis = $media->media_type === MediaType::Image
                ? $ai->analyze($media, max(0.1, min((float) config('aimv.ai.image_timeout'), $request->imageSecondsRemaining() - 5.0)), includeFused: false)
                : $ai->analyze($media);

        } catch (AiServiceException $e) {
            // أخطاء عابرة (الخدمة متوقفة/مهلة): نترك الطابور يعيد المحاولة، وبعد آخر محاولة يُستدعى failed()
            // Images use one request within their shared deadline; no automatic resubmission.
            if ($media->media_type !== MediaType::Image && $e->retryable && $this->attempts() < $this->tries) {
                // يعود الطلب إلى «في قائمة الانتظار» حتى لا تبقى صفحة التقدم عالقة على «جارٍ التحليل»
                $request->forceFill(['status' => 'pending', 'progress' => 5, 'stage' => 'queued'])->save();
                throw $e;
            }
            $this->markFailed($request, $e->reason, $e);

            return;
        }

        // المرحلة 4: حفظ النتيجة (90%)
        $request->refresh();
        $request->expireImageAnalysis();
        if ($request->status->isFinal()) {
            return;
        }
        $request->forceFill(['progress' => 90, 'stage' => 'saving'])->save();
        $recorder->record($request, $analysis);

        $fusedPending = collect(data_get($analysis->raw, 'image_audit.models', []))
            ->contains(fn ($model) => ($model['key'] ?? null) === 'fused_inpainting_localizer' && ($model['status'] ?? null) === 'pending');
        if ($media->media_type === MediaType::Image && $fusedPending) {
            AnalyzeImageLocalizationJob::dispatch($request->id);
        }
    }

    public function failed(Throwable $exception): void
    {
        $request = VerificationRequest::with(['mediaFile', 'user'])->find($this->verificationRequestId);

        if ($request && ! $request->status->isFinal()) {
            $reason = $exception instanceof AiServiceException ? $exception->reason : 'unexpected';
            $this->markFailed($request, $reason, $exception);
        }
    }

    private function markFailed(VerificationRequest $request, string $reason, ?Throwable $e = null): void
    {
        Log::error('Verification analysis failed', [
            'request' => $request->reference_number,
            'reason' => $reason,
            'exception' => $e ? get_class($e).': '.$e->getMessage() : null,
        ]);

        // نخزّن الرمز فقط؛ تُترجم الرسالة عند العرض ولا تُسرَّب تفاصيل تقنية للمستخدم
        $request->forceFill([
            'status' => 'failed',
            'progress' => 0,
            'stage' => null,
            'error_message' => $reason,
            'completed_at' => now(),
        ])->save();

        ActivityLog::record('verification.failed', 'فشل تحليل طلب تحقق', $request, ['reason' => $reason], $request->user);

        if (! $request->user->isGuestSystem()) {
            $request->user->notify(new VerificationFailed($request));
        }
    }
}
