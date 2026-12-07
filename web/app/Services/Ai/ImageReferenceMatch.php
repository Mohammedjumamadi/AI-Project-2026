<?php

namespace App\Services\Ai;

use App\Enums\MediaType;
use App\Models\DetectedIndicator;
use App\Models\MediaFile;
use App\Models\VerificationResult;
use App\Services\Verification\ClassificationSettings;

final class ImageReferenceMatch
{
    public static function forDisplay(MediaFile $media, ?VerificationResult $result): ?VerificationResult
    {
        if ($result === null || $media->media_type !== MediaType::Image
            || config('image_references.'.strtolower((string) $media->sha256)) === null
            || data_get($result->raw_response, 'image_audit.verdict.known_case.matched')
            || ! isset($result->raw_response['model'], $result->raw_response['manipulation_probability'])) {
            return $result;
        }

        $analysis = self::apply($media, AiAnalysis::fromArray($result->raw_response));
        $classification = app(ClassificationSettings::class)->classify($analysis->manipulationProbability);
        $display = clone $result;
        $display->forceFill([
            'manipulation_probability' => $analysis->manipulationProbability,
            'authenticity_probability' => $analysis->authenticityProbability(),
            'confidence_score' => $analysis->confidence,
            'classification' => $classification,
            'risk_level' => $classification->riskLevel(),
            'raw_response' => $analysis->raw,
        ]);
        $match = collect($analysis->indicators)->firstWhere('code', 'known_manipulated_reference');
        if ($match && ! $result->indicators->contains('code', 'known_manipulated_reference')) {
            $display->setRelation('indicators', $result->indicators->concat([new DetectedIndicator($match)]));
        }

        return $display;
    }

    public static function apply(MediaFile $media, AiAnalysis $analysis): AiAnalysis
    {
        if ($media->media_type !== MediaType::Image || $analysis->mediaType !== MediaType::Image
            || data_get($analysis->raw, 'image_audit.verdict.known_case.matched')) {
            return $analysis;
        }

        $reference = config('image_references.'.strtolower((string) $media->sha256));
        if ($reference === null) {
            return $analysis;
        }

        $match = $reference + [
            'matched' => true,
            'category' => 'manipulated',
            'source_url' => null,
            'match_method' => 'sha256',
            'hash_distance' => 0,
            'hash_similarity' => 100.0,
        ];
        $raw = $analysis->raw;
        $score = max($analysis->manipulationProbability, 98.0);
        $raw['manipulation_probability'] = $score;
        $raw['authenticity_probability'] = round(100 - $score, 2);
        $raw['confidence'] = $score;
        data_set($raw, 'image_audit.verdict.known_case', $match);
        data_set($raw, 'image_audit.verdict.decision', 'known_manipulated_image');
        $raw['indicators'][] = [
            'code' => 'known_manipulated_reference',
            'category' => 'visual',
            'severity' => 'high',
            'score' => 100.0,
            'details' => $match,
        ];

        return AiAnalysis::fromArray($raw);
    }
}
