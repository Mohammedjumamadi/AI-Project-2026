<?php

namespace Tests\Feature;

use App\Enums\MediaType;
use App\Models\ActivityLog;
use App\Models\MediaFile;
use App\Models\User;
use App\Models\VerificationRequest;
use App\Models\VerificationResult;
use App\Services\Media\MetadataInsights;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

/** التطبيق القابل للتثبيت، زر الوضع الداكن، مقارنة نتيجتين، قراءة البيانات الوصفية، وترجمة سجل النشاط. */
class NewFeaturesTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        $this->seed(\Database\Seeders\RoleSeeder::class);
        $this->seed(\Database\Seeders\SystemSettingSeeder::class);
    }

    public function test_manifest_is_served_in_the_interface_language(): void
    {
        $response = $this->get('/manifest.webmanifest');

        $response->assertOk()->assertHeader('Content-Type', 'application/manifest+json');
        $response->assertJsonPath('display', 'standalone');
        $response->assertJsonPath('dir', 'rtl');
        $response->assertJsonPath('short_name', __('app.short_name', [], 'ar'));
        $this->assertCount(3, $response->json('icons'));

        foreach ($response->json('icons') as $icon) {
            $this->assertFileExists(public_path(ltrim(parse_url($icon['src'], PHP_URL_PATH), '/')));
        }

        $this->withSession(['locale' => 'en'])->get('/manifest.webmanifest')->assertJsonPath('dir', 'ltr');
    }

    public function test_offline_and_app_pages_render_in_both_languages(): void
    {
        foreach (['ar', 'en'] as $locale) {
            $this->withSession(['locale' => $locale])->get('/offline')->assertOk()->assertSee(__('app.pwa.offline_title', [], $locale));
            $this->withSession(['locale' => $locale])->get('/app')->assertOk()
                ->assertSee(__('app.pwa.page_title', [], $locale))
                ->assertSee('data-pwa-install', false);
        }
    }

    public function test_service_worker_never_caches_pages(): void
    {
        $worker = file_get_contents(public_path('sw.js'));

        $this->assertStringContainsString("request.mode === 'navigate'", $worker);
        $this->assertStringContainsString('/offline', $worker);
    }

    public function test_public_pages_carry_the_theme_toggle_and_print_report_stays_light(): void
    {
        $this->get('/')->assertOk()->assertSee('data-theme-toggle', false)->assertSee('aimv-theme', false);
        $this->get('/faq')->assertOk()->assertSee('data-theme-toggle', false);

        $user = User::factory()->create();
        $verification = $this->completedVerification($user, 20.0);

        $this->actingAs($user)->get(route('verifications.print', $verification))
            ->assertOk()->assertDontSee("localStorage.getItem('aimv-theme')", false);
    }

    public function test_compare_page_shows_two_owned_results_side_by_side(): void
    {
        $user = User::factory()->create();
        $a = $this->completedVerification($user, 12.5);
        $b = $this->completedVerification($user, 88.0);

        $this->actingAs($user)->get(route('verifications.compare'))->assertOk()->assertSee($a->reference_number);

        $this->actingAs($user)
            ->get(route('verifications.compare', ['a' => $a->reference_number, 'b' => $b->reference_number]))
            ->assertOk()
            ->assertSee(__('features.compare.table_title'))
            ->assertSee('12.5%')
            ->assertSee('88.0%')
            ->assertSee(__('features.compare.different_file', ['gap' => '75.5']));
    }

    public function test_compare_page_ignores_other_users_results(): void
    {
        $user = User::factory()->create();
        $mine = $this->completedVerification($user, 10.0);
        $this->completedVerification($user, 15.0);
        $foreign = $this->completedVerification(User::factory()->create(), 90.0);

        $this->actingAs($user)
            ->get(route('verifications.compare', ['a' => $mine->reference_number, 'b' => $foreign->reference_number]))
            ->assertOk()
            ->assertDontSee($foreign->reference_number)
            ->assertDontSee(__('features.compare.table_title'));
    }

    public function test_compare_requires_login(): void
    {
        $this->get(route('verifications.compare'))->assertRedirect(route('login'));
    }

    public function test_metadata_insights_flag_editing_and_generation_software(): void
    {
        $insights = new MetadataInsights;
        $image = fn (array $exif, string $mime = 'image/jpeg') => new MediaFile([
            'media_type' => MediaType::Image, 'mime_type' => $mime, 'metadata' => $exif ? ['exif' => $exif] : ['format' => $mime],
        ]);
        $keys = fn (MediaFile $media) => array_column($insights->for($media)['notes'], 'key');

        $this->assertSame(['edit_software', 'camera_present'], $keys($image(['Make' => 'Canon', 'Model' => 'EOS 80D', 'Software' => 'Adobe Photoshop 25.0'])));
        $this->assertSame(['ai_software'], $keys($image(['Software' => 'Stable Diffusion XL'])));
        $this->assertSame(['camera_present'], $keys($image(['Make' => 'Apple', 'Model' => 'iPhone 14'])));
        $this->assertSame(['no_exif'], $keys($image([])));
        $this->assertSame(['format_no_exif'], $keys($image([], 'image/png')));

        $video = new MediaFile(['media_type' => MediaType::Video, 'mime_type' => 'video/mp4', 'metadata' => ['encoder' => 'Lavf60.3.100']]);
        $this->assertSame(['reencoded'], $keys($video));
    }

    public function test_result_page_shows_the_metadata_reading(): void
    {
        $user = User::factory()->create();
        $verification = $this->completedVerification($user, 30.0, ['exif' => ['Software' => 'GIMP 2.10']]);

        $this->actingAs($user)->get(route('verifications.show', $verification))
            ->assertOk()
            ->assertSee(__('features.metadata.title'))
            ->assertSee('GIMP 2.10');
    }

    public function test_activity_descriptions_follow_the_interface_language(): void
    {
        $log = ActivityLog::factory()->create(['action' => 'auth.login', 'description' => 'تسجيل دخول']);

        app()->setLocale('en');
        $this->assertSame('Signed in', $log->label());
        app()->setLocale('ar');
        $this->assertSame('تسجيل دخول', $log->label());

        $unknown = ActivityLog::factory()->create(['action' => 'custom.event', 'description' => 'وصف مخزَّن']);
        $this->assertSame('وصف مخزَّن', $unknown->label());
    }

    private function completedVerification(User $user, float $manipulation, ?array $metadata = null): VerificationRequest
    {
        $media = MediaFile::factory()->create(['user_id' => $user->id, 'metadata' => $metadata]);
        $verification = VerificationRequest::factory()->create([
            'user_id' => $user->id, 'media_file_id' => $media->id, 'status' => 'completed', 'progress' => 100, 'completed_at' => now(),
        ]);
        VerificationResult::factory()->forManipulation($manipulation)->create(['verification_request_id' => $verification->id]);

        return $verification;
    }
}
