@if ($media->media_type === \App\Enums\MediaType::Image)
    @php
        $audit = data_get($result->raw_response, 'image_audit', []);
        $auditModels = data_get($audit, 'models', []);
        $auditMode = data_get($audit, 'mode', $result->providerUsed() === 'local_ensemble' ? 'local' : 'external_provider');
        $verdict = data_get($audit, 'verdict', []);
        $verdictDecision = (string) data_get($verdict, 'decision', '');
        $verdictKey = 'verifications.show.image_audit.verdict.'.$verdictDecision;
        $sourceClaim = data_get($verdict, 'source_claim', []);
        $knownCase = data_get($verdict, 'known_case', []);

        if (! is_array($auditModels) || count($auditModels) === 0) {
            $gen = $result->indicators->firstWhere('code', 'model_ai_generated_score');
            $face = $result->indicators->firstWhere('code', 'model_deepfake_score');
            $fused = $result->indicators->firstWhere('code', 'ai_edit_localization');
            $faceCount = (int) data_get($result->raw_response, 'deepfake.faces_detected', 0);
            $auditModels = [
                ['key' => 'image_gen', 'status' => $gen ? 'used' : 'not_recorded', 'score' => $gen?->score],
                ['key' => 'image_face', 'status' => $face ? 'used' : ($faceCount > 0 ? 'not_recorded' : 'not_applicable'), 'score' => $face?->score],
                ['key' => 'fused_inpainting_localizer', 'status' => $fused ? 'used' : 'not_recorded', 'score' => $fused?->score],
            ];
        }

        $usedAuditModels = collect($auditModels)->where('status', 'used');
        $attentionAuditModels = collect($auditModels)->filter(fn ($model) => in_array($model['status'] ?? '', ['pending', 'downloading', 'error', 'unavailable'], true));
        $pendingAudit = collect($auditModels)->contains(fn ($model) => ($model['key'] ?? '') === 'fused_inpainting_localizer' && ($model['status'] ?? '') === 'pending');
    @endphp

    <section class="image-audit" aria-labelledby="image-audit-title" @if ($pendingAudit) data-image-audit-pending="true" data-status-url="{{ $statusUrl }}" @endif>
        <div class="image-audit-head">
            <div>
                <h2 id="image-audit-title">{{ __('verifications.show.image_audit.title') }}</h2>
                <p>{{ $pendingAudit ? __('verifications.show.image_audit.local_pending_note') : ($auditMode === 'local' ? __('verifications.show.image_audit.local_note') : __('verifications.show.image_audit.external_note')) }}</p>
            </div>
            <span class="image-audit-mode {{ $auditMode === 'local' ? 'is-local' : 'is-external' }}">
                <i class="bi {{ $auditMode === 'local' ? 'bi-pc-display' : 'bi-cloud' }}" aria-hidden="true"></i>
                {{ $auditMode === 'local' ? __('verifications.show.image_audit.local_mode') : __('verifications.show.image_audit.external_mode') }}
            </span>
        </div>

        @if ($verdictDecision !== '' && \Illuminate\Support\Facades\Lang::has($verdictKey.'.title'))
            <div class="image-audit-verdict is-{{ $verdictDecision }}" role="status">
                <span class="image-audit-verdict-mark" aria-hidden="true">
                    <i class="bi {{ in_array($verdictDecision, ['likely_ai_generated', 'known_ai_generated_image', 'likely_face_manipulated', 'likely_manipulated', 'conflicting_evidence', 'possible_local_edit', 'known_manipulated_image'], true) ? 'bi-exclamation-diamond' : 'bi-shield-check' }}"></i>
                </span>
                <div class="image-audit-verdict-copy">
                    <span class="image-audit-verdict-label">{{ __('verifications.show.image_audit.verdict.label') }}</span>
                    <h3>{{ __($verdictKey.'.title') }}</h3>
                    <p>{{ __($verdictKey.'.help') }}</p>
                    @if (data_get($sourceClaim, 'found') && data_get($sourceClaim, 'name'))
                        <p class="image-audit-source-claim">
                            <strong>{{ __('verifications.show.image_audit.verdict.source') }}:</strong>
                            {{ data_get($sourceClaim, 'name') }}
                            · {{ __('verifications.show.image_audit.verdict.signature_unverified') }}
                        </p>
                    @endif
                    @if (data_get($knownCase, 'matched') && data_get($knownCase, 'source'))
                        <p class="image-audit-source-claim">
                            <strong>{{ __('verifications.show.image_audit.verdict.known_match_source') }}:</strong>
                            @if (data_get($knownCase, 'source_url'))
                                <a href="{{ data_get($knownCase, 'source_url') }}" target="_blank" rel="noopener noreferrer">{{ data_get($knownCase, 'source') }}</a>
                            @else
                                {{ data_get($knownCase, 'source') }}
                            @endif
                            · {{ __('verifications.show.image_audit.verdict.known_match_method') }}
                        </p>
                    @endif
                </div>
            </div>
        @endif

        <div class="image-audit-quick" aria-label="{{ __('verifications.show.image_audit.summary') }}">
            @foreach ($usedAuditModels as $model)
                @php $modelKey = 'verifications.show.image_audit.models.'.($model['key'] ?? ''); @endphp
                @if (\Illuminate\Support\Facades\Lang::has($modelKey.'.title'))
                    <span class="image-audit-chip">
                        {{ __($modelKey.'.title') }}
                        @if (isset($model['score']) && is_numeric($model['score']))
                            <strong class="ltr-text">{{ number_format((float) $model['score'], 1) }}%</strong>
                        @endif
                    </span>
                @endif
            @endforeach
            @foreach ($attentionAuditModels as $model)
                @php
                    $modelKey = 'verifications.show.image_audit.models.'.($model['key'] ?? '');
                    $statusKey = 'verifications.show.image_audit.status.'.($model['status'] ?? 'not_recorded');
                @endphp
                @if (\Illuminate\Support\Facades\Lang::has($modelKey.'.title'))
                    <span class="image-audit-chip is-pending">
                        {{ __($modelKey.'.title') }} · {{ \Illuminate\Support\Facades\Lang::has($statusKey) ? __($statusKey) : '' }}
                    </span>
                @endif
            @endforeach
        </div>

        <details class="image-audit-details">
            <summary>
                <span>{{ __('verifications.show.image_audit.details') }}</span>
                <span class="image-audit-details-count">{{ count($auditModels) }}</span>
            </summary>
            <div class="row g-3 pt-3">
                @foreach ($auditModels as $model)
                    @php
                        $key = (string) ($model['key'] ?? '');
                        $status = (string) ($model['status'] ?? 'not_recorded');
                        $score = isset($model['score']) && is_numeric($model['score']) ? (float) $model['score'] : null;
                        $modelKey = 'verifications.show.image_audit.models.'.$key;
                        $statusKey = 'verifications.show.image_audit.status.'.$status;
                    @endphp
                    @if (\Illuminate\Support\Facades\Lang::has($modelKey.'.title'))
                        <div class="col-md-6 col-xl-4">
                            <article class="image-audit-card h-100">
                                <div class="image-audit-card-head">
                                    <h3>{{ __($modelKey.'.title') }}</h3>
                                    <span class="image-audit-status is-{{ $status }}">{{ \Illuminate\Support\Facades\Lang::has($statusKey) ? __($statusKey) : __('verifications.show.image_audit.status.not_recorded') }}</span>
                                </div>
                                <p>{{ __($modelKey.'.help') }}</p>
                                @if ($score !== null)
                                    <div class="image-audit-score-row">
                                        <span>{{ __('verifications.show.image_audit.model_score') }}</span>
                                        <strong class="ltr-text">{{ number_format($score, 1) }}%</strong>
                                    </div>
                                    <div class="image-audit-track" role="progressbar" aria-valuenow="{{ round($score) }}" aria-valuemin="0" aria-valuemax="100" aria-label="{{ __('verifications.show.image_audit.model_score') }}">
                                        <span style="width: {{ min(100, max(0, $score)) }}%"></span>
                                    </div>
                                @else
                                    <p class="image-audit-no-score mb-0">{{ __('verifications.show.image_audit.no_score') }}</p>
                                @endif
                            </article>
                        </div>
                    @endif
                @endforeach
            </div>
            <p class="image-audit-note">{{ __('verifications.show.image_audit.score_note') }}</p>
        </details>
    </section>
@endif
