# Vividora MCP server — Claude से सीधे Vividora चलाएँ

Claude (Claude Code / Claude Desktop) इससे आपके Vividora में **voice बना सकता है, image से 3D, 3D character video, Auto SFX** — सब आपकी API key से।
फ़ाइल: `server/tools/vividora_mcp.py` (सिर्फ़ Python 3.9+, कुछ install नहीं करना)।

## Tools
**Editing (नया):** `vividora_list_projects` · `vividora_get_timeline` · `vividora_edit` · `vividora_look_at_frame` · `vividora_render` ·
`vividora_list_library` · `vividora_upload_file`

**बनाना:** `vividora_whoami` · `vividora_list_voices` · `vividora_text_to_speech` · `vividora_image_to_3d` · `vividora_list_models3d` ·
`vividora_character_video` · `vividora_auto_sfx` · `vividora_job_status` · `vividora_download_file`

### Editing कैसे चलता है
1. `vividora_get_timeline` — cuts (recording के सेकंड), titles / clips / sounds / music (output के सेकंड, यानी कट के बाद), transcript की lines।
2. `vividora_edit` — `ops` की list, एक के बाद एक; कोई भी गलत हो तो कुछ भी सेव नहीं होता (`dry_run: true` से पहले जाँच)।
   ops: `add_title`, `add_clip`, `add_sound`, `set_music`, `update`, `move`, `trim`, `split`, `delete`, `cut`, `set_cut`, `remove_cut`,
   `set` (look / transition / magnetic / caption_style / burn_captions)।
3. `vividora_look_at_frame` — उस सेकंड का तैयार frame तस्वीर के रूप में (Claude उसे देख सकता है)।
4. `vividora_render` — export (`draft: true` = जल्दी 720p), `save_to` में video सेव।

हर edit editor जैसा ही सेव होता है और Version history में "API: …" नाम से रहता है — पसंद न आए तो History से वापस।
**ध्यान:** जिस project को कोई editor में खोले बैठा है, उस पर agent से edit न कराएँ (editor अपनी copy उसके ऊपर सेव कर देगा) — पहले editor बंद करें या बाद में reload करें।

उदाहरण: *"मेरे 'Goa trip' project में 3 से 6 सेकंड तक 'Day 1' title लगाओ, 10 से 12 सेकंड का हिस्सा काटो और वहाँ dissolve लगाओ, फिर 2 सेकंड पर frame दिखाओ"*

## Setup (आपके PC पर, जहाँ Claude चलता है)
1. Python 3 होना चाहिए (`python --version`)। नहीं तो https://www.python.org/downloads/
2. Vividora खोलें → **API & Integrations** → नई key बनाएँ (`vk_…`) — सिर्फ़ एक बार दिखती है, कॉपी कर लें।
3. `vividora_mcp.py` फ़ाइल अपने PC पर रखें (GitHub repo से: `server/tools/vividora_mcp.py`), जैसे `C:\tools\vividora_mcp.py`।
4. **Claude Code:** PowerShell में
   ```
   claude mcp add vividora --env VIVIDORA_URL=https://studio.vividbrandify.com --env VIVIDORA_API_KEY=vk_आपकी_key -- python C:\tools\vividora_mcp.py
   ```
5. **Claude Desktop:** Settings → Developer → Edit Config → `claude_desktop_config.json` में:
   ```json
   { "mcpServers": { "vividora": { "command": "python", "args": ["C:\\tools\\vividora_mcp.py"],
       "env": { "VIVIDORA_URL": "https://studio.vividbrandify.com", "VIVIDORA_API_KEY": "vk_आपकी_key" } } } }
   ```
   फिर Claude Desktop पूरा बंद करके दोबारा खोलें।
6. जाँच: Claude से कहें — *"vividora_whoami चलाओ"*। user और role दिखे तो जुड़ गया।

## इस्तेमाल के उदाहरण
- "इस script की हिंदी narration बनाओ और `D:\out\voice.wav` में सेव करो" → `vividora_text_to_speech`
- "chair.png से 3D model बनाओ" → `vividora_image_to_3d`
- "इस timeline पर Auto SFX की योजना बनाओ, density high" → `vividora_auto_sfx`

## सुरक्षा
- Key `viewer`/`editor` role तक सीमित रखें; admin key MCP में न डालें।
- Key लीक हो तो Dashboard से revoke करें। Config फ़ाइल किसी को न भेजें।
- Claude के हर tool call पर 120 requests/min की limit लागू है।

## Agent skill (pipeline for Claude Code and similar)
`agents/claude-code/vividora-documentary/SKILL.md` is a ready skill: copy the folder to `~/.claude/skills/` (or a project's `.claude/skills/`) and the agent
runs topic → scenes → build → Shorts/Series with approval gates, using the tools above. Tools like
[OpenMontage](https://github.com/OpenMontageInc/OpenMontage) (AGPL-3.0, an agentic video studio for coding assistants) work the same way — an agent
following stage skills — so Vividora can be the "render backend" they call over MCP. No OpenMontage code is copied here (licence differs).
