#!/bin/sh
cd /d/provenant/video/film6assets
node render.mjs benchmark_16x9.html benchmark_16x9.mp4 1920 1080 10
node render.mjs benchmark_9x16.html benchmark_9x16.mp4 1080 1920 10
node render.mjs problem_16x9.html problem_16x9.mp4 1920 1080 28
node render.mjs problem_9x16.html problem_9x16.mp4 1080 1920 28
