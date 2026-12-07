<?php

// Safe messages shown to users when analysis fails. Technical details are only written to the logs.
return [
    'service_unavailable' => 'The analysis service is currently unavailable. You can retry shortly.',
    'timeout' => 'Image analysis took longer than allowed. Try again shortly and check that the analysis service is running.',
    'rejected' => 'The analysis service rejected this file. It may be corrupt or in an unsupported format.',
    'invalid_response' => 'The analysis service response could not be understood. The issue was logged.',
    'no_model' => 'No analysis model is currently available for this type of content.',
    'file_missing' => 'The original file is no longer available (it may have been deleted after the retention period).',
    'queue_offline' => 'Analysis processing timed out in queue. Please verify queue worker service or click retry.',
    'provider_unavailable' => 'Unable to connect to the requested analysis provider. Please check configuration and network.',
    'unexpected' => 'An unexpected error occurred during analysis. The issue was logged.',
];

