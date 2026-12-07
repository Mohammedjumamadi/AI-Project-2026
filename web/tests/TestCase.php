<?php

namespace Tests;

use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use Illuminate\Support\Sleep;

abstract class TestCase extends BaseTestCase
{
    protected function setUp(): void
    {
        parent::setUp();

        // إعادة محاولة تحليل الصور تنتظر ثوانٍ بين المحاولات؛ في الاختبارات لا ننتظر فعليًا
        Sleep::fake();
    }
}
