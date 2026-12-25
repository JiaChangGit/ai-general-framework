# 成品像不像 AI 做的

交出去的文字、動畫、旁白、網頁讓人覺得「像 AI 做的」時才讀。先請使用者說是哪裡，再用 `agf make natural` 找地方；命令的說明在 [cli.md](../cli.md)，標準怎麼量的在[研究紀錄](../../studies/records/natural-2026-12-22.md)。

| 種類 | 命令 | 看什麼 |
|---|---|---|
| 文字 | `natural text` | 用詞是不是一直換、小句長短是不是太平均、三項並列、「不是…而是…」、引號強調 |
| 動畫 | `natural motion` | 動作長短和間隔是不是都一樣、有沒有同時開始的 |
| 旁白 | `natural voice` | 念錯的字（會擋）；停頓、一口氣的長短、音高只和真人的範圍並排，不給分數 |
| 網頁與圖 | `natural page` | 常見的 AI 網頁樣子，和對比太低這類錯誤 |

- 錯誤要擋：字疊在一起、超出畫面、念錯字。習慣只提醒：90 分以上去看它指的地方，不要為了降分數改掉對的句子。
- 分數不能拿來判斷別人有沒有用 AI。真人的作品也會超過 90，改寫過的模型文字也會很低。
- 分數不等於使用者的感覺。第一次盲測（只有一位受試者，2026-12-22）裡，分數和他的選擇多半不一致，照分數改寫過的文字也沒有讓他覺得更自然。以使用者說的為準，不要為了降分數改寫整篇。
- 要知道分數和人的感覺合不合，用 `natural vote` 做盲測，至少 12 題。別家的 AI 不能代替人投票：它們很會認模型的文字，和使用者的感覺卻對不上。

網頁檢查和旁白各要一個容器，都在斷網時執行。在框架的資料夾裡建一次：

```bash
docker build -t agf-impeccable:4.13.16 templates/natural
```

```bash
docker build -t agf-voice:1 templates/voice
```

旁白的模型要另外下載，放在同一個資料夾：[openbmb/VoxCPM2](https://huggingface.co/openbmb/VoxCPM2)（約 5 GB，放 `VoxCPM2/`）和 [faster-whisper-large-v3-turbo](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo)（約 1.6 GB，放 `whisper/`），下載後核對網頁上的 SHA-256。顯示卡要 8 GB，在 RTX 4060 筆電版上，25 秒的旁白約 30 秒做完；沒有顯示卡時聽寫仍可用，念旁白會很慢。

```bash
AGF_VOICE_MODELS=$HOME/models templates/voice/run.sh work python /tools/speak.py script.txt voice.wav "三十多歲的男性，像在跟朋友說明一件事，語速中等"
```

```bash
AGF_VOICE_MODELS=$HOME/models templates/voice/run.sh work python /tools/listen.py script.txt voice.wav heard.json
```

聲音是照描述做出來的，不模仿真人；不要拿別人的錄音去複製聲音。稿子一行是一段，`[1.2]` 單獨一行是停 1.2 秒。模型主要用簡體訓練，腳本會先把字轉成簡體再念（直接念繁體，每 100 個字念錯 2.7 個；轉過以後 1.1 個；聽寫對真人朗讀自己也會聽錯 1.4 個）；破音字、人名和英文縮寫最容易念錯，念錯就換個寫法（例如用同音字）或換一個種子重做那一段。
