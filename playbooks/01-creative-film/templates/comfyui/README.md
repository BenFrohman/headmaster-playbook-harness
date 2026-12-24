# Hold the Light v2 — ComfyUI LTX-2.5 + Wan 2.2 Workflow Package

Dark neo rainy Austin / Tokyo music video. Cast: **the Builder**, **Claudia** (teammate, equal), **Sven** (holds the line).
Every shot starts from its locked still `v2_sh01.png` … `v2_sh16.png` in `../example_project/` (all 1280×720, 16:9).

| File | What it is |
|---|---|
| `agenti_ltx25_workflow.json` | **Main workflow.** Official ComfyUI *LTX-2.5 Image to Video* template, preloaded with `v2_sh01.png`, the SH-01 motion prompt + look block + audio cue. Distilled model, two-pass (half-res → latent x2 upscale), tiled VAE decode, video + synced audio out. |
| `agenti_ltx25_flf2v_workflow.json` | Optional *LTX-2.5 First & Last Frame* variant for keyframe pinning (force a shot to travel from frame A to frame B). |
| `agenti_wan22_i2v_workflow.json` | *Wan 2.2 A14B Image-to-Video* (fp8) motion fallback, preloaded with `v2_sh01.png`, 1280×720, 5 s. Silent output (Wan I2V has no audio). |
| `shot_prompts.json` | All 16 shots: first-frame filename, reference sheets used, motion prompt, audio cue, and the full prompt to paste. |
| `build_workflows.py` | Regenerates the three workflows from `official_templates/` (unmodified Comfy-Org templates) + `../shots.json`. |
| `official_templates/` | Source templates from `Comfy-Org/workflow_templates` (LTX-2.5 I2V / FLF2V / DFR, Wan 2.2 14B I2V). |

## 1. Install / update ComfyUI
LTX-2.5 needs a current ComfyUI (native LTX-2.5 nodes). Update to the latest stable or nightly. If a node shows as missing when you load the workflow, update ComfyUI.

## 2. Get model access
The LTX-2.5 files live in the gated repo **https://huggingface.co/Lightricks/LTX-2.5**. Open it, accept the license, and wait for approval. Downloads fail without access. Then log in on the GPU machine:
```bash
pip install -U "huggingface_hub[cli]"
hf auth login          # paste a Hugging Face read token
```

## 3a. Models for a 32 GB GPU (e.g. RTX 5090): INT8 ConvRot
Run from your `ComfyUI/` folder:
```bash
hf download Lightricks/LTX-2.5 diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors --local-dir models
hf download Lightricks/LTX-2.5 text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors --local-dir models
hf download Lightricks/LTX-2.5 vae/ltx-2.5-video-vae-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 vae/ltx-2.5-audio-vae-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors --local-dir models
# optional, only if you turn on prompt_enhance (~5 GB):
hf download Comfy-Org/gemma-4 text_encoders/gemma4_e2b_it_int8_convrot.safetensors --local-dir models
```
Sizes: transformer 21.5 GB, text encoder 15.4 GB, video VAE 1.5 GB, audio VAE 0.4 GB, upscaler 1.0 GB. ComfyUI offloads the text encoder, so this fits 32 GB.
If the decode runs out of VRAM, open the subgraph and switch the video `VAELoader` to `ltx-2.5-video-vae-conv-bf16.safetensors` (lighter conv decoder, slightly softer faces):
```bash
hf download Lightricks/LTX-2.5 vae/ltx-2.5-video-vae-conv-bf16.safetensors --local-dir models
```

## 3b. Models for 48–80 GB GPUs: BF16
```bash
hf download Lightricks/LTX-2.5 diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 vae/ltx-2.5-video-vae-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 vae/ltx-2.5-audio-vae-bf16.safetensors --local-dir models
hf download Lightricks/LTX-2.5 latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors --local-dir models
```
Sizes: transformer 42.0 GB, text encoder 26.3 GB. After loading, open the **Image to Video (LTX-2.5)** subgraph node and pick the two BF16 files in its model dropdowns (they default to the INT8 ConvRot files).
(An NVFP4 distilled transformer, 18.7 GB, also exists for Blackwell cards; the INT8 ConvRot build is the one the official templates ship with.)

## 3c. Wan 2.2 A14B I2V models (optional fallback)
```bash
B=https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files
wget -P models/diffusion_models $B/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors
wget -P models/diffusion_models $B/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors
wget -P models/loras $B/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors
wget -P models/loras $B/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors
wget -P models/vae $B/vae/wan_2.1_vae.safetensors
wget -P models/text_encoders https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors
```

Expected layout:
```
ComfyUI/models/
├── diffusion_models/  ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors   (or ...-bf16)
│                      wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors
│                      wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors
├── text_encoders/     gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors        (or ...-bf16)
│                      gemma4_e2b_it_int8_convrot.safetensors   (optional prompt enhancer)
│                      umt5_xxl_fp8_e4m3fn_scaled.safetensors
├── loras/             wan2.2_i2v_lightx2v_4steps_lora_v1_{high,low}_noise.safetensors
├── vae/               ltx-2.5-video-vae-bf16.safetensors, ltx-2.5-audio-vae-bf16.safetensors, wan_2.1_vae.safetensors
└── latent_upscale_models/ ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors
```

## 4. Drop in the locked stills
Copy the 16 locked stills into ComfyUI's input folder (keep the filenames):
```bash
cp ../example_project/v2_sh01.png ../example_project/v2_sh02.png \
   ../example_project/v2_sh03.png ../example_project/v2_sh04.png \
   ../example_project/v2_sh05.png ../example_project/v2_sh06.png \
   ../example_project/v2_sh07.png ../example_project/v2_sh08.png \
   ../example_project/v2_sh09.png ../example_project/v2_sh10.png \
   ../example_project/v2_sh11.png ../example_project/v2_sh12.png \
   ../example_project/v2_sh13.png ../example_project/v2_sh14.png \
   ../example_project/v2_sh15.png ../example_project/v2_sh16.png \
   /path/to/ComfyUI/input/
# or simply:  cp ../example_project/v2_sh*.png /path/to/ComfyUI/input/
```
If ComfyUI runs on another machine or in the cloud, upload the same files through the **Load First Frame** node's upload button instead.

## 5. Run
1. Drag `agenti_ltx25_workflow.json` onto the ComfyUI canvas.
2. **Load First Frame (v2_shXX.png)** → choose the shot's still.
3. Open the **Image to Video (LTX-2.5 Distilled)** node and paste that shot's `prompt` from `shot_prompts.json`. Defaults: duration 5 s, 24 fps, 16:9 at 0.9 MP (about 1280×736), prompt enhancer off.
4. Queue. **Save Video + Audio** writes `ComfyUI/output/video/hold_the_light_v2/v2_sh01_*.mp4`. Change the prefix per shot (e.g. `.../v2_sh07`) so takes stay labelled by shot number.
5. **Test small first (pipeline rule):** render at most 4 takes, review them for face match, wardrobe, tungsten-scale material (matte gunmetal, never chrome) and fluid motion, then batch the rest.
6. Known weak shots from the v2 preview to re-shoot first: `v2_sh03` (leaning over the rail) and `v2_sh09` (must read as teammates side by side, not a face-off). `v2_sh13`–`v2_sh16` were still stand-ins and need real takes.

## 6. Consistency rules
- Always start from the locked still for that shot. Never feed an earlier generated frame back in as a character reference.
- Keep the look block (in every prompt in `shot_prompts.json`) unchanged across shots.
- Reference sheets for review: `../example_project/refs/ref_protagonist.png`, `ref_claudia.png`, `ref_sven.png`, `ref_tungsten_scales.png`, plus the v2 environment sheets `env_tokyo_rain.png`, `env_austin_2049.png`, `env_skyline_dawn.png`.

## Notes
- The workflows are UI-format JSON built on the official templates, so they load by drag-and-drop. They were checked for valid JSON and intact links, but they have not been run here: this machine has no GPU and the LTX-2.5 repo is gated.
- LTX-2.5 audio is generated ambience/SFX. The music video's soundtrack is the Suno track (Original Take 1), laid in during the ffmpeg cut.
