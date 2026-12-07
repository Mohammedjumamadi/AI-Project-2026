@extends('layouts.panel')

@section('title', __('features.compare.title'))

@php
    use App\Enums\MediaType;

    $fmtTime = fn (?float $s) => $s === null ? null : sprintf('%02d:%02d', intdiv((int) $s, 60), (int) $s % 60);
    $optionLabel = fn ($item) => \Illuminate\Support\Str::limit($item->mediaFile->original_name, 40).' — #'.$item->reference_number;
    $sides = ['a' => $a, 'b' => $b];
@endphp

@section('content')
    <div class="dash-page-head">
        <div>
            <h1 class="dash-welcome">{{ __('features.compare.title') }}</h1>
            <p class="text-muted mb-0 small">{{ __('features.compare.lead') }}</p>
        </div>
        <a href="{{ route('verifications.index') }}" class="btn btn-outline-primary">
            <i class="bi bi-clock-history me-1" aria-hidden="true"></i> {{ __('nav.history') }}
        </a>
    </div>

    @if ($options->count() < 2)
        <div class="aimv-card card-body-pad text-center py-5">
            <i class="bi bi-layout-split display-5 text-muted d-block mb-3" aria-hidden="true"></i>
            <p class="text-muted mb-3">{{ __('features.compare.need_two') }}</p>
            <a href="{{ route('verifications.create') }}" class="btn btn-primary">
                <i class="bi bi-cloud-arrow-up-fill me-1" aria-hidden="true"></i> {{ __('dashboard.new_verification') }}
            </a>
        </div>
    @else
        <form method="GET" class="aimv-card card-body-pad p-3 mb-4">
            <div class="row g-3 align-items-end">
                @foreach (['a' => $a, 'b' => $b] as $key => $selected)
                    <div class="col-md-5">
                        <label for="pick-{{ $key }}" class="form-label small mb-1">{{ __('features.compare.pick_'.$key) }}</label>
                        <select id="pick-{{ $key }}" name="{{ $key }}" class="form-select" required>
                            <option value="">{{ __('features.compare.choose') }}</option>
                            @foreach ($options as $option)
                                <option value="{{ $option->reference_number }}" @selected($selected?->is($option))>{{ $optionLabel($option) }}</option>
                            @endforeach
                        </select>
                    </div>
                @endforeach
                <div class="col-md-2 d-grid">
                    <button type="submit" class="btn btn-primary">
                        <i class="bi bi-layout-split me-1" aria-hidden="true"></i> {{ __('features.compare.submit') }}
                    </button>
                </div>
            </div>
        </form>

        @if ($a && $b && $a->is($b))
            <div class="notice-box is-warning mb-4">{{ __('features.compare.same_pick') }}</div>
        @endif

        @if ($ready)
            @php
                $sameFile = $a->mediaFile->sha256 === $b->mediaFile->sha256;
                $rows = [
                    'classification' => fn ($v) => $v->result->classification->label(),
                    'risk' => fn ($v) => $v->result->risk_level->label(),
                    'confidence' => fn ($v) => number_format($v->result->confidence_score, 1).'%',
                    'authenticity' => fn ($v) => number_format($v->result->authenticity_probability, 1).'%',
                    'manipulation' => fn ($v) => number_format($v->result->manipulation_probability, 1).'%',
                    'indicators' => fn ($v) => (string) $v->result->indicators->count(),
                    'type' => fn ($v) => $v->mediaFile->media_type->label(),
                    'size' => fn ($v) => $v->mediaFile->humanSize(),
                    'dimensions' => fn ($v) => $v->mediaFile->width && $v->mediaFile->height ? $v->mediaFile->width.' × '.$v->mediaFile->height : '—',
                    'duration' => fn ($v) => $fmtTime($v->mediaFile->duration_seconds) ?? '—',
                    'model' => fn ($v) => $v->result->model_name.' v'.$v->result->model_version,
                    'analyzed_at' => fn ($v) => $v->result->completed_at?->translatedFormat('j F Y - H:i') ?? '—',
                ];
                $ltrRows = ['confidence', 'authenticity', 'manipulation', 'indicators', 'size', 'dimensions', 'duration', 'model'];
                $gap = abs($a->result->manipulation_probability - $b->result->manipulation_probability);
            @endphp

            <div class="compare-note {{ $sameFile ? 'is-same' : 'is-different' }} mb-4" role="status">
                <i class="bi {{ $sameFile ? 'bi-files' : 'bi-file-diff' }} mt-1" aria-hidden="true"></i>
                <span>{{ $sameFile ? __('features.compare.same_file') : __('features.compare.different_file', ['gap' => number_format($gap, 1)]) }}</span>
            </div>

            <div class="compare-grid mb-4">
                @foreach ($sides as $key => $item)
                    <section class="compare-col aimv-card" aria-labelledby="side-{{ $key }}">
                        <div class="card-head">
                            <h2 id="side-{{ $key }}" class="text-break">{{ __('features.compare.side_'.$key) }}: {{ \Illuminate\Support\Str::limit($item->mediaFile->original_name, 36) }}</h2>
                            <x-verdict-badge :value="$item->result->classification" />
                        </div>
                        <div class="card-body-pad">
                            <div class="compare-preview mb-3">
                                @if ($item->mediaFile->existsOnDisk())
                                    @if ($item->mediaFile->media_type === MediaType::Image)
                                        <img src="{{ route('verifications.media', $item) }}" alt="{{ __('verifications.show.preview_alt') }}" loading="lazy">
                                    @elseif ($item->mediaFile->media_type === MediaType::Video)
                                        <video controls preload="metadata" src="{{ route('verifications.media', $item) }}"></video>
                                    @else
                                        <audio controls preload="metadata" src="{{ route('verifications.media', $item) }}"></audio>
                                    @endif
                                @else
                                    <span class="text-muted small p-3 text-center">{{ __('verifications.show.file_unavailable') }}</span>
                                @endif
                            </div>
                            <div class="d-grid gap-3">
                                <x-prob-meter :value="$item->result->authenticity_probability" :label="__('verifications.show.authenticity')" tone="real" />
                                <x-prob-meter :value="$item->result->manipulation_probability" :label="__('verifications.show.manipulation')" tone="fake" />
                            </div>
                            <a href="{{ route('verifications.show', $item) }}" class="btn btn-outline-primary btn-sm mt-3">
                                <i class="bi bi-eye me-1" aria-hidden="true"></i> {{ __('features.compare.open') }}
                            </a>
                        </div>
                    </section>
                @endforeach
            </div>

            <section class="aimv-card mb-4" aria-labelledby="compare-table-title">
                <div class="card-head">
                    <h2 id="compare-table-title">{{ __('features.compare.table_title') }}</h2>
                    <span class="small text-muted">{{ __('features.compare.diff_hint') }}</span>
                </div>
                <div class="table-responsive">
                    <table class="compare-table">
                        <thead>
                            <tr>
                                <th scope="col">{{ __('features.compare.item') }}</th>
                                <th scope="col">{{ __('features.compare.side_a') }}</th>
                                <th scope="col">{{ __('features.compare.side_b') }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            @foreach ($rows as $key => $value)
                                @php $va = $value($a); $vb = $value($b); $diff = $va !== $vb; @endphp
                                <tr>
                                    <th scope="row">{{ __('features.compare.rows.'.$key) }}</th>
                                    <td @class(['is-diff' => $diff]) data-label="{{ __('features.compare.side_a') }}"><span @class(['ltr-text' => in_array($key, $ltrRows, true)])>{{ $va }}</span></td>
                                    <td @class(['is-diff' => $diff]) data-label="{{ __('features.compare.side_b') }}"><span @class(['ltr-text' => in_array($key, $ltrRows, true)])>{{ $vb }}</span></td>
                                </tr>
                            @endforeach
                            <tr>
                                <th scope="row">{{ __('verifications.show.sha256') }}</th>
                                <td @class(['is-diff' => ! $sameFile]) data-label="{{ __('features.compare.side_a') }}"><span class="hash">{{ $a->mediaFile->sha256 }}</span></td>
                                <td @class(['is-diff' => ! $sameFile]) data-label="{{ __('features.compare.side_b') }}"><span class="hash">{{ $b->mediaFile->sha256 }}</span></td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </section>

            <div class="notice-box is-warning small">{{ __('features.compare.disclaimer') }}</div>
        @endif
    @endif
@endsection
