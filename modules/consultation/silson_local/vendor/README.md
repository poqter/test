# Browser OCR assets

Pinned upstream assets, served by the component from the same origin. No CDN, telemetry,
or CDN fallback at runtime. Use the non-SIMD LSTM core for broader mobile compatibility.

- tesseract.js 7.0.0: dist/tesseract.min.js, dist/worker.min.js and license notices.
- tesseract.js-core 7.0.0: tesseract-core-lstm.js and matching WASM.
- tessdata_fast tag 4.1.0: kor and eng traineddata, gzip -n -9, Apache-2.0.
