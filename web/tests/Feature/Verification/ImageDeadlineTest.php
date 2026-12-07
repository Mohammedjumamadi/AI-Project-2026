<?php

namespace Tests\Feature\Verification;

use App\Enums\RequestStatus;
use App\Jobs\AnalyzeMediaJob;
use App\Models\User;
use App\Models\VerificationRequest;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\UploadedFile;
use Illuminate\Support\Facades\Http;
use Tests\Support\FakesAiService;
use Tests\TestCase;

class ImageDeadlineTest extends TestCase
{
    use FakesAiService, RefreshDatabase;

    public function test_status_expires_a_stuck_image_within_thirty_seconds(): void
    {
        $owner = User::factory()->create();
        $request = VerificationRequest::factory()->create([
            'user_id' => $owner->id, 'status' => RequestStatus::Analyzing,
            'started_at' => now()->subSeconds(28),
        ]);
        $this->actingAs($owner)->getJson(route('verifications.status', $request))
            ->assertOk()->assertJsonPath('failed', true)->assertJsonPath('final', true);
        $this->assertSame('timeout', $request->fresh()->error_message);
    }

    public function test_overdue_queued_image_is_not_sent_for_analysis(): void
    {
        Http::fake();
        $request = VerificationRequest::factory()->create(['created_at' => now()->subSeconds(30)]);
        app()->call([new AnalyzeMediaJob($request->id), 'handle']);
        $this->assertSame('timeout', $request->fresh()->error_message);
        Http::assertNothingSent();
    }

    public function test_a_late_hive_response_does_not_replace_a_timeout_with_a_result(): void
    {
        $this->setUpFakeStorage();
        $this->freezeTime();
        Http::fake(function () {
            $this->travel(31)->seconds();

            return Http::response($this->fakeAnalysis(92.8), 200);
        });
        $this->actingAs(User::factory()->create())->post(route('verifications.store'), [
            'media_type' => 'image', 'consent' => '1',
            'file' => UploadedFile::fake()->createWithContent('photo.jpg', $this->jpegBytes()),
        ])->assertRedirect();
        $request = VerificationRequest::firstOrFail();
        $this->assertSame('timeout', $request->error_message);
        $this->assertNull($request->result);
        Http::assertSentCount(1);
    }

    public function test_an_existing_completed_result_is_preserved(): void
    {
        $request = VerificationRequest::factory()->status(RequestStatus::Completed)->create([
            'started_at' => now()->subMinute(),
        ]);
        $this->assertFalse($request->expireImageAnalysis());
        $this->assertSame(RequestStatus::Completed, $request->fresh()->status);
    }

    public function test_video_keeps_its_own_longer_processing_limit(): void
    {
        $request = VerificationRequest::factory()->create(['started_at' => now()->subMinute()]);
        $request->mediaFile->update(['media_type' => 'video']);
        $request->unsetRelation('mediaFile');
        $this->assertNull($request->imageSecondsRemaining());
        $this->assertFalse($request->expireImageAnalysis());
    }
}
