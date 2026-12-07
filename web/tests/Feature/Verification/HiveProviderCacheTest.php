<?php

namespace Tests\Feature\Verification;

use App\Models\User;
use App\Models\VerificationRequest;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\UploadedFile;
use Tests\Support\FakesAiService;
use Tests\TestCase;

class HiveProviderCacheTest extends TestCase
{
    use FakesAiService, RefreshDatabase;

    public function test_switching_to_hive_does_not_reuse_a_local_model_result(): void
    {
        $this->setUpFakeStorage();
        $user = User::factory()->create();
        $upload = function () use ($user) {
            $this->actingAs($user)->post(route('verifications.store'), [
                'media_type' => 'image', 'consent' => '1',
                'file' => UploadedFile::fake()->createWithContent('photo.jpg', $this->jpegBytes()),
            ])->assertRedirect();
        };
        $this->fakeAiReturns($this->fakeAnalysis(40));
        $upload();
        config(['aimv.ai.image_provider' => 'hive']);
        $this->fakeAiReturns($this->fakeAnalysis(92.8, override: [
            'model' => ['name' => 'Hive Detect AI Engine', 'version' => 'v3'],
            'provider_used' => 'hive',
        ]));
        $upload();
        $latest = VerificationRequest::latest('id')->firstOrFail();
        $this->assertNull($latest->reused_from_id);
        $this->assertSame('Hive Detect AI Engine', $latest->result->model_name);
        $this->assertSame('v3', $latest->result->model_version);
    }
}
