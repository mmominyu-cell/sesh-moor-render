# sesh-moor-render

Cloud render pipeline for Bengali folk-horror 3D animation (Blender, code-built
scenes). Frame ranges are split across parallel GitHub Actions runners
(free and unlimited on this public repo), then encoded into an MP4 artifact.

## How to render

1. Put a self-contained Blender Python scene script in `scenes/`. It must
   accept `-- --start <f> --end <f> --out <dir> --engine eevee|cycles` and
   write `frame_%04d.png` files into the output dir (see
   `scenes/test_scene.py`).
2. Run the **Blender render (parallel chunks)** workflow from the Actions tab
   (workflow_dispatch) with script path, frame range, chunk count (max 20)
   and engine — or bump `trigger.txt` to run the default 48-frame test.
3. Download the `final-render` artifact (MP4) from the finished run.
   Per-chunk PNGs are kept 7 days, the MP4 30 days.

Notes: runners have no GPU; Eevee runs on llvmpipe (software GL) under Xvfb,
Cycles runs on CPU. Blender 4.2.9 is downloaded from download.blender.org and
cached between runs. Scenes are built by Python scripts, so no binary
`.blend` files are committed.

## বাংলায়

এই রিপোতে আমাদের 3D অ্যানিমেশনের রেন্ডার GitHub-এর ফ্রি মেশিনে ভাগ করে
চালানো হয় — একসাথে অনেকগুলো মেশিনে ফ্রেম ভাগ হয়ে রেন্ডার হয়, শেষে
MP4 তৈরি হয়ে যায়। Actions ট্যাব থেকে workflow চালালেই হবে; তৈরি ভিডিও
run-এর `final-render` artifact থেকে নামাতে হবে।
