<?php

namespace Tests\Feature\Verification;

use App\Models\VerificationResult;
use Tests\TestCase;

class ProviderComparisonViewTest extends TestCase
{
    public function test_comparison_preserves_scores_and_marks_unconfigured_services_without_zero(): void
    {
        $result = new VerificationResult(['raw_response' => [
            'provider_used' => 'hive',
            'technical' => ['provider_results' => [
                ['provider' => 'hive', 'name' => 'Hive', 'status' => 'success', 'score' => 92.8],
                ['provider' => 'sightengine', 'name' => 'Sightengine', 'status' => 'not_configured'],
            ]],
        ]]);
        $html = view('partials.provider-results', compact('result'))->render();
        $this->assertStringContainsString('92.8%', $html);
        $this->assertStringContainsString('Sightengine', $html);
        $this->assertStringNotContainsString('0.0%', $html);
        $this->assertStringContainsString(__('features.providers.states.not_configured'), $html);
    }
}
