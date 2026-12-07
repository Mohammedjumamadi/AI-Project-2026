<?php

namespace App\Jobs;

use App\Enums\MediaType;
use App\Models\ActivityLog;
use App\Models\ModelVersion;
use App\Models\VerificationRequest;
use App\Models\VerificationResult;
use App\Notifications\VerificationCompleted;
use App\Services\Ai\AiClient;
use App\Services\Ai\AiServiceException;
use App\Services\Verification\ClassificationSettings;
use App\Services\Verification\ExplanationBuilder;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Bus\Dispatchable;
use Illuminate\Queue\InteractsWithQueue;
use Illuminate\Queue\SerializesModels;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Throwable;

/** Add the slower FUSED edit map after the quick result is already visible. */
class AnalyzeImageLocalizationJob implements ShouldQueue
{
    use Dispatchable, InteractsWithQueue, Queueable, SerializesModels;

    public int $tries = 3;

    public int $timeout = 300;

    public function __construct(public readonly int $verificationRequestId)
    {
        $this->onQueue(config('aimv.analysis_queue'));
    }

    public function backoff(): array
    {
        return [15, 45];
    }

    public function handle(AiClient $ai, ClassificationSettings $settings): void
    {
        $request = VerificationRequest::with(['mediaFile', 'result.indicators', 'result.modelVersion', 'user'])
            ->find($this->verificationRequestId);

        if (! $request || $request->mediaFile->media_type !== MediaType::Image || ! $request->result) {
            return;
        }

        $result = $request->result;
        if ($this->fusedState($result) !== 'pending' || ! $request->mediaFile->existsOnDisk()) {
            return;
        }

        try {
            $localization = $ai->localizeImage($request->mediaFile);
        } catch (AiServiceException $exception) {
            if ($exception->retryable && $this->attempts() < $this->tries) {
                throw $exception;
            }
            $this->markFailed($result->id, $exception->getMessage());

            return;
        }

        $score = min(100.0, max(0.0, (float) $localization['score']));
        $classificationChanged = false;

        DB::transaction(function () use ($request, $result, $localization, $score, $settings, &$classificationChanged) {
            $locked = VerificationResult::query()->whereKey($result->id)->lockForUpdate()->first();
            if (! $locked || $this->fusedState($locked) !== 'pending') {
                return;
            }

            $raw = $locked->raw_response ?? [];
            $oldClassification = $locked->classification;
            $probability = max((float) $locked->manipulation_probability, $score);
            $classification = $settings->classify($probability);
            $fusedUrl = 'https://huggingface.co/aonuzhdin/FUSED';
            $modelName = mb_substr($locked->model_name.' + FUSED inpainting detector', 0, 150);
            $modelVersion = mb_substr($locked->model_version.'+fused', 0, 50);
            $modelVersionRow = ModelVersion::firstOrCreate(
                ['name' => $modelName, 'version' => $modelVersion, 'media_type' => MediaType::Image->value],
                ['source_url' => $fusedUrl, 'license' => 'MIT', 'description' => 'Local image edit detection and localization ensemble'],
            );

            $models = (array) data_get($raw, 'image_audit.models', []);
            foreach ($models as &$model) {
                if (($model['key'] ?? null) === 'fused_inpainting_localizer') {
                    $model['status'] = 'used';
                    $model['score'] = $score;
                }
            }
            unset($model);
            data_set($raw, 'image_audit.models', $models);
            data_set($raw, 'image_audit.mode', 'local');

            $verdict = (array) data_get($raw, 'image_audit.verdict', []);
            $signals = (array) data_get($verdict, 'signals', []);
            if ($score >= 85.0 && ! in_array('localized_edit_model_high', $signals, true)) {
                $signals[] = 'localized_edit_model_high';
            }
            $decision = (string) data_get($verdict, 'decision', 'inconclusive');
            if ($score >= 85.0) {
                $decision = in_array($decision, ['likely_ai_generated', 'likely_face_manipulated'], true)
                    ? 'likely_manipulated'
                    : 'possible_local_edit';
            } elseif ($decision === 'inconclusive' && ! (bool) data_get($verdict, 'source_claim.found', false)) {
                $generationScores = collect($models)
                    ->whereIn('key', ['image_gen', 'image_gen_community_forensics'])
                    ->where('status', 'used')
                    ->pluck('score')
                    ->filter(fn ($value) => is_numeric($value))
                    ->map(fn ($value) => (float) $value)
                    ->values();
                $faceModel = collect($models)->firstWhere('key', 'image_face');
                $faceIsLow = (int) data_get($raw, 'deepfake.faces_detected', 0) === 0
                    || (($faceModel['status'] ?? null) === 'used' && (float) ($faceModel['score'] ?? 100) <= 20.0);
                if ($generationScores->count() >= 2 && $generationScores->max() <= 20.0 && $faceIsLow && $score <= 20.0) {
                    $decision = 'no_strong_evidence';
                }
            }
            data_set($raw, 'image_audit.verdict.decision', $decision);
            data_set($raw, 'image_audit.verdict.signals', array_values(array_unique($signals)));
            data_set($raw, 'image_audit.verdict.localized_edit_score', $score);
            data_set($raw, 'image_audit.verdict.localized_edit_status', 'used');

            data_set($raw, 'manipulation_probability', round($probability, 2));
            data_set($raw, 'authenticity_probability', round(100 - $probability, 2));
            data_set($raw, 'confidence', round(max($probability, 100 - $probability), 2));
            data_set($raw, 'model.name', $modelName);
            data_set($raw, 'model.version', $modelVersion);
            data_set($raw, 'model.source', trim((string) data_get($raw, 'model.source').', '.$fusedUrl, ', '));
            data_set($raw, 'model.license', trim((string) data_get($raw, 'model.license').', MIT', ', '));

            $components = (array) data_get($raw, 'model.components', []);
            $components[] = [
                'key' => 'fused_inpainting_localizer',
                'hf_id' => 'aonuzhdin/FUSED',
                'revision' => 'fused_opensdi.pth',
                'license' => 'mit',
                'task' => 'ai_inpainting_detection_and_localization',
            ];
            data_set($raw, 'model.components', $components);

            $existingProcessing = (float) data_get($raw, 'processing_time', $locked->processing_time);
            $localizationTime = max(0.0, (float) ($localization['processing_time'] ?? 0));
            data_set($raw, 'processing_time', round($existingProcessing + $localizationTime, 2));
            data_set($raw, 'ai_editing.model_score', $score);
            data_set($raw, 'ai_editing.detected', (bool) data_get($raw, 'ai_editing.detected', false) || $score >= 70);

            $locked->indicators()->updateOrCreate(
                ['code' => 'ai_edit_localization'],
                [
                    'category' => 'model',
                    'severity' => 'info',
                    'score' => $score,
                    'description' => 'يفحص FUSED آثار التعديل الموضعي ويرسم المنطقة المحتملة.',
                    'details' => [
                        'model' => 'aonuzhdin/FUSED',
                        'localization_overlay_b64' => $localization['overlay_b64'],
                        'localization_overlay_mime' => $localization['overlay_mime'] ?? 'image/jpeg',
                        'preview_width' => (int) ($localization['preview_width'] ?? 0),
                        'preview_height' => (int) ($localization['preview_height'] ?? 0),
                        'checkpoint' => (string) ($localization['checkpoint'] ?? ''),
                        'experimental' => true,
                    ],
                ],
            );

            $locked->forceFill([
                'manipulation_probability' => $probability,
                'authenticity_probability' => round(100 - $probability, 2),
                'confidence_score' => round(max($probability, 100 - $probability), 2),
                'classification' => $classification,
                'risk_level' => $classification->riskLevel(),
                'model_version_id' => $modelVersionRow->id,
                'model_name' => $modelName,
                'model_version' => $modelVersion,
                'processing_time' => round($existingProcessing + $localizationTime, 2),
                'raw_response' => $raw,
            ])->save();

            $locked->load('indicators');
            $locked->forceFill([
                'explanation' => (new ExplanationBuilder)->build($locked, MediaType::Image, 'ar'),
            ])->save();

            $request->forceFill([
                'status' => $classification->requestStatus(),
                'progress' => 100,
                'stage' => 'done',
            ])->save();
            $classificationChanged = $oldClassification !== $classification;
        });

        $request->refresh();
        ActivityLog::record('verification.localization_completed', 'اكتمل فحص مواضع تعديل الصورة', $request, [
            'score' => $score,
        ], $request->user);

        if ($classificationChanged && ! $request->user->isGuestSystem()) {
            $request->user->notify(new VerificationCompleted($request->fresh('result')));
        }
    }

    public function failed(Throwable $exception): void
    {
        $result = VerificationRequest::find($this->verificationRequestId)?->result;
        if ($result) {
            $this->markFailed($result->id, $exception->getMessage());
        }
    }

    private function markFailed(int $resultId, string $message): void
    {
        Log::warning('FUSED image localization failed after the quick result was shown', [
            'verification_result_id' => $resultId,
            'error' => mb_substr($message, 0, 300),
        ]);

        $result = VerificationResult::find($resultId);
        if (! $result) {
            return;
        }

        $raw = $result->raw_response ?? [];
        $models = (array) data_get($raw, 'image_audit.models', []);
        foreach ($models as &$model) {
            if (($model['key'] ?? null) === 'fused_inpainting_localizer' && ($model['status'] ?? null) === 'pending') {
                $model['status'] = 'error';
            }
        }
        unset($model);
        data_set($raw, 'image_audit.models', $models);
        $result->forceFill(['raw_response' => $raw])->save();
    }

    private function fusedState(VerificationResult $result): ?string
    {
        foreach ((array) data_get($result->raw_response, 'image_audit.models', []) as $model) {
            if (($model['key'] ?? null) === 'fused_inpainting_localizer') {
                return $model['status'] ?? null;
            }
        }

        return null;
    }
}
