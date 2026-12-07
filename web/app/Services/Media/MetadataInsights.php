<?php

namespace App\Services\Media;

use App\Enums\MediaType;
use App\Models\MediaFile;

use App\Models\VerificationResult;

/**
 * قراءة مساندة للبيانات الوصفية المخزّنة مع الملف (EXIF للصور، ووسوم الحاوية للفيديو والصوت).
 * لا تغيّر نتيجة النموذج ولا نسبه؛ هي ملاحظات يقرؤها المستخدم بجانب النتيجة،
 * لأن البيانات الوصفية تُحذف بسهولة (منصات التواصل تحذفها) ويمكن تزويرها.
 */
class MetadataInsights
{
    /** برامج توليد الصور بالذكاء الاصطناعي التي تكتب اسمها في حقل Software. */
    private const AI_TOOLS = [
        'stable diffusion', 'midjourney', 'dall-e', 'dall·e', 'dalle', 'firefly', 'comfyui', 'automatic1111',
        'novelai', 'leonardo', 'ideogram', 'imagen', 'image creator', 'invokeai', 'fooocus', 'flux',
    ];

    /** برامج تعديل الصور الشائعة. */
    private const EDITORS = [
        'photoshop', 'lightroom', 'gimp', 'snapseed', 'picsart', 'facetune', 'faceapp', 'canva', 'pixelmator',
        'affinity', 'paint.net', 'capture one', 'luminar', 'remini', 'meitu', 'vsco', 'pixlr',
    ];

    /**
     * @return array{facts: list<array{key: string, value: string}>, notes: list<array{tone: string, key: string, params: array<string, string>}>}
     */
    public function for(MediaFile $media, ?VerificationResult $result = null): array
    {
        $meta = $media->metadata ?? [];

        return $media->media_type === MediaType::Image
            ? $this->image($media, $meta, $result)
            : $this->container($meta);
    }

    private function image(MediaFile $media, array $meta, ?VerificationResult $result = null): array
    {
        $exif = is_array($meta['exif'] ?? null) ? $meta['exif'] : [];
        $facts = [];
        $notes = [];

        $camera = trim(($exif['Make'] ?? '').' '.($exif['Model'] ?? ''));

        if ($camera !== '') {
            $facts[] = ['key' => 'camera', 'value' => $camera];
        }
        foreach (['Software' => 'software', 'DateTimeOriginal' => 'captured_at', 'DateTime' => 'modified_at'] as $tag => $key) {
            if (! empty($exif[$tag])) {
                $facts[] = ['key' => $key, 'value' => (string) $exif[$tag]];
            }
        }

        $software = mb_strtolower((string) ($exif['Software'] ?? ''));
        $aiTool = $this->firstMatch($software, self::AI_TOOLS);
        $editor = $this->firstMatch($software, self::EDITORS);

        if ($aiTool !== null) {
            $notes[] = $this->note('warn', 'ai_software', ['software' => (string) $exif['Software']]);
        } elseif ($editor !== null) {
            $notes[] = $this->note('warn', 'edit_software', ['software' => (string) $exif['Software']]);
        }

        if ($camera !== '' && $aiTool === null) {
            $notes[] = $this->note('ok', 'camera_present', ['camera' => $camera]);
        }

        if (! empty($exif['DateTimeOriginal']) && ! empty($exif['DateTime']) && $exif['DateTimeOriginal'] !== $exif['DateTime']) {
            $notes[] = $this->note('info', 'modified_after_capture');
        }

        if (! empty($meta['has_gps'])) {
            $notes[] = $this->note('info', 'has_gps');
        }

        if ($exif === []) {
            $notes[] = $this->note('info', $media->mime_type === 'image/jpeg' ? 'no_exif' : 'format_no_exif');
        }

        // دمج بيانات C2PA والمنشأ الرقمي إن وجدت في النتيجة
        if ($result !== null) {
            $provenance = $result->c2paProvenance();
            if (! empty($provenance['c2pa_present'])) {
                $statusVal = ! empty($provenance['has_signature']) ? 'موثق بتوقيع رقمي (Valid Signature)' : 'موجود (Present)';
                $facts[] = ['key' => 'c2pa_status', 'value' => $statusVal];
                $claimGen = $provenance['claim_generator'] ?? 'Content Credentials';
                if ($claimGen) {
                    $facts[] = ['key' => 'c2pa_claim_generator', 'value' => (string) $claimGen];
                    $notes[] = $this->note('ok', 'c2pa_detected', ['generator' => (string) $claimGen]);
                }
                if (! empty($provenance['has_signature'])) {
                    $notes[] = $this->note('ok', 'c2pa_signed');
                }
            }

            $sourceData = $result->sourceAttribution();
            $sourceName = is_array($sourceData) ? ($sourceData['source'] ?? null) : $sourceData;
            if ($sourceName && $sourceName !== 'مصدر غير محدد' && is_string($sourceName)) {
                $facts[] = ['key' => 'source_model', 'value' => $sourceName];
                $notes[] = $this->note('warn', 'source_identified', ['source' => $sourceName]);
            }
        }

        return ['facts' => $facts, 'notes' => $notes];
    }


    private function container(array $meta): array
    {
        $facts = [];
        $notes = [];

        foreach (['encoder' => 'encoder', 'creation_time' => 'created_at'] as $tag => $key) {
            if (! empty($meta[$tag])) {
                $facts[] = ['key' => $key, 'value' => (string) $meta[$tag]];
            }
        }

        if (str_starts_with(mb_strtolower((string) ($meta['encoder'] ?? '')), 'lavf')) {
            $notes[] = $this->note('info', 'reencoded');
        }

        return ['facts' => $facts, 'notes' => $notes];
    }

    private function firstMatch(string $haystack, array $needles): ?string
    {
        if ($haystack === '') {
            return null;
        }

        foreach ($needles as $needle) {
            if (str_contains($haystack, $needle)) {
                return $needle;
            }
        }

        return null;
    }

    /** @return array{tone: string, key: string, params: array<string, string>} */
    private function note(string $tone, string $key, array $params = []): array
    {
        return ['tone' => $tone, 'key' => $key, 'params' => $params];
    }
}
