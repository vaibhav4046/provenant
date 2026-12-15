#!/bin/sh
cd /d/provenant/video/film6assets
node render.mjs architecture_16x9.html architecture_16x9.mp4 1920 1080 16
node render.mjs architecture_9x16.html architecture_9x16.mp4 1080 1920 16
