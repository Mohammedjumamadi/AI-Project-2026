<?php

namespace Tests\Feature\Verification;

use App\Enums\RequestStatus;
use App\Jobs\AnalyzeMediaJob;
use App\Models\User;
use App\Models\VerificationRequest;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\UploadedFile;
use Illuminate\Support\Facades\Queue;
use Tests\Support\FakesAiService;
use Tests\TestCase;

class AnalysisQueueIsolationTest extends TestCase
{
    use FakesAiService, RefreshDatabase;

    public function test_uploads_use_the_installations_analysis_queue(): void
    {
        $this->setUpFakeStorage();
        Queue::fake();
        config(['aimv.analysis_queue' => 'analysis-this-copy']);

        $this->actingAs(User::factory()->create())->post(route('verifications.store'), [
            'media_type' => 'image',
            'file' => UploadedFile::fake()->createWithContent('photo.jpg', $this->jpegBytes()),
            'consent' => '1',
        ])->assertRedirect();

        Queue::assertPushedOn('analysis-this-copy', AnalyzeMediaJob::class);
    }

    public function test_worker_processes_local_upload_without_consuming_another_copys_queue(): void
    {
        $this->setUpFakeStorage();
        $this->fakeAiReturns($this->fakeAnalysis());
        config(['queue.default' => 'database', 'aimv.analysis_queue' => 'analysis-this-copy']);
        AnalyzeMediaJob::dispatch(999999)->onQueue('analysis');

        $this->actingAs(User::factory()->create())->post(route('verifications.store'), [
            'media_type' => 'image',
            'file' => UploadedFile::fake()->createWithContent('photo.jpg', $this->jpegBytes()),
            'consent' => '1',
        ])->assertRedirect();

        $this->assertSame(RequestStatus::Pending, VerificationRequest::firstOrFail()->status);
        $this->artisan('analysis:work', ['--once' => true])->assertSuccessful();
        $this->assertSame(RequestStatus::Completed, VerificationRequest::firstOrFail()->status);
        $this->assertDatabaseHas('jobs', ['queue' => 'analysis']);
        $this->assertDatabaseMissing('jobs', ['queue' => 'analysis-this-copy']);
    }
}
