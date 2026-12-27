# 寫 Linux kernel 模組和驅動

**不要載入使用者自己的 kernel**：模組出錯，整台電腦會當掉。在丟棄式的虛擬機裡試，它的 kernel 打開了檢查，會抓到讀寫錯記憶體（KASAN）、可能的死結（lockdep）、在不能睡的地方睡著，和卡住不動。**它不會發現忘了還的記憶體**（試過 kmemleak，漏了 80 塊都沒報），這一項要自己一個一個對。

第一次要建映像檔，會下載幾百 MB，先問使用者。之後一次大約半分鐘。要有 Docker，不用管理員密碼。

```console
docker build -t agf-kernel-vm 框架根目錄/templates/kernel-vm
docker run --rm --memory 2500m --cpus 2 --device /dev/kvm -v "$PWD":/src:ro agf-kernel-vm
```

第二行在模組的資料夾裡執行。它會建置、載入、執行同一個資料夾裡的 `test.sh`、拿掉模組，最後一行是 `RESULT: PASS` 或 `RESULT: FAIL` 和原因。`test.sh` 是你寫的檢查，在虛擬機裡用 root 跑，錯了就回傳非 0，一分鐘內要跑完。先照上面那一行試，**不要因為自己看不到 `/dev/kvm` 就改掉**：Codex 的沙箱把它藏起來，docker 還是用得到。真的回報沒有這個裝置，才拿掉 `--device /dev/kvm`，加上 `-e LIMIT=400`，會慢很多。

## 順序

1. 先寫 `test.sh`：使用者會怎麼用這個裝置，就怎麼測。再加上兩個程式同時用、給太長或錯的輸入、開著裝置時拿掉模組、中途被 Ctrl-C。
2. 找 kernel 裡最像的現成驅動，照它的寫法。能用 `misc_register`、`devm_` 開頭的函式、regmap、kfifo 這些現成的，就不要自己寫。
3. 每一步失敗時，把前面做好的照相反的順序收回來。這是驅動最常見的錯。
4. 等待用 `wait_event_interruptible`，醒來要再檢查一次條件，被訊號打斷要回 `-ERESTARTSYS`。拿著 spinlock 或在中斷裡不能睡。
5. 暫存器用 `readl`、`writel` 這一類函式讀寫，不用 `volatile`（[原因](https://docs.kernel.org/process/volatile-considered-harmful.html)）。每一個記憶體屏障旁邊，寫清楚它在防什麼。
6. 要真的裝置才能測的部分，看 QEMU 有沒有模擬它。沒有就分開寫：碰硬體的那幾行另外放，其餘用 [KUnit](https://docs.kernel.org/dev-tools/kunit/) 測，並告訴使用者哪些沒在硬體上跑過。

要送進 Linux kernel 的，再讀 [contributing.md](contributing.md)，並照 [kernel 自己的檢查表](https://docs.kernel.org/process/submit-checklist.html)。
