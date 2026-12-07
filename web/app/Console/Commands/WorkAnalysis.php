<?php

namespace App\Console\Commands;

use Illuminate\Console\Command;

class WorkAnalysis extends Command
{
    protected $signature = 'analysis:work {--once} {--stop-when-empty} {--sleep=2} {--timeout=900} {--max-time=3600}';

    protected $description = 'Process analysis jobs belonging to this installation and its private storage';

    public function handle(): int
    {
        return $this->call('queue:work', [
            '--queue' => config('aimv.analysis_queue'),
            '--once' => (bool) $this->option('once'),
            '--stop-when-empty' => (bool) $this->option('stop-when-empty'),
            '--sleep' => $this->option('sleep'),
            '--timeout' => $this->option('timeout'),
            '--max-time' => $this->option('max-time'),
        ]);
    }
}
