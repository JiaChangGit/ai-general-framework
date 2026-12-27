# Vale：英文用語檢查

文件用的英文規則，由框架自帶，不用 `vale sync` 下載。Vale 是 MIT 授權，在固定 digest 的容器裡斷網、唯讀、以一般使用者身分執行（[資安流程](../../docs/details/security-process.md)第 2 級；映像檔的底層套件有已知漏洞，斷網使用時碰不到，見 [third-party.json](../../docs/third-party.json)）。

在要檢查的資料夾執行，`FRAMEWORK` 換成框架的路徑：

```console
docker run --rm --network none --read-only --user "$(id -u):$(id -g)" -v "$PWD":/docs:ro -v FRAMEWORK/templates/vale:/vale:ro -w /docs jdkato/vale@sha256:44df32de81a633335c5c4c3c3431afee884ed6495e66b23367b84b035990d127 --config=/vale/.vale.ini README.md
```

規則只抓確定的套話（`styles/AGF/`）：空泛的開場與結尾、`not just X, but Y`、一段裡過多的破折號，以及一小份常見的機器腔片語。中文沒有驗證，不要拿來檢查中文。抓到的只是線索，清楚的原文就保留。
