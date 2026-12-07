@php
    $providerRows = data_get($result->raw_response, 'technical.provider_results', []);
    $primaryProvider = data_get($result->raw_response, 'provider_used');
@endphp
@if (is_array($providerRows) && count($providerRows))
    <section class="card border-0 shadow-sm mb-4" aria-label="{{ __('features.providers.title') }}">
        <div class="card-body">
            <h2 class="h5">{{ __('features.providers.title') }}</h2>
            <p class="small text-muted">{{ __('features.providers.help') }}</p>
            <div class="table-responsive">
                <table class="table align-middle mb-0">
                    <thead><tr>
                        <th>{{ __('features.providers.service') }}</th>
                        <th>{{ __('features.providers.score') }}</th>
                        <th>{{ __('features.providers.deepfake_score') }}</th>
                        <th>{{ __('features.providers.status') }}</th>
                    </tr></thead>
                    <tbody>
                    @foreach ($providerRows as $providerRow)
                        <tr>
                            <th scope="row"><span dir="ltr">{{ $providerRow['name'] ?? '' }}</span>
                                @if (($providerRow['provider'] ?? null) === $primaryProvider)
                                    <span class="badge bg-primary">{{ __('features.providers.primary') }}</span>
                                @endif
                            </th>
                            <td dir="ltr">{{ isset($providerRow['score']) ? number_format((float) $providerRow['score'], 1).'%' : '—' }}</td>
                            <td dir="ltr">{{ isset($providerRow['deepfake_score']) ? number_format((float) $providerRow['deepfake_score'], 1).'%' : '—' }}</td>
                            <td>{{ __('features.providers.states.'.($providerRow['status'] ?? 'unavailable')) }}</td>
                        </tr>
                    @endforeach
                    </tbody>
                </table>
            </div>
        </div>
    </section>
@endif
