# Schedify 學生專用版 — 雲端部署

此為 Django 獨立學生課表管理網站的部署來源，保留原專案 MIT 授權（見 LICENSE）及原始說明 README-original.md。原版作者 Apollo Yang。此分支調整為個人課表、作業、考試、行事曆、個人報表功能。

## 重要事項

- 本套件不包含舊的 SQLite 資料庫、真實帳號、測試資料、密碼、原本的 Django SECRET_KEY 或 .venv。
- 原電腦的課表資料不會自動搬到雲端；新站的使用者要重新註冊。保留本機備份。
- 正式環境必須使用 PostgreSQL、環境變數中的隨機 SECRET_KEY 及明確的主機名稱。正式環境會關閉 DEBUG、要求 HTTPS、使用 secure cookies，並限制資料庫的外部連線。
- 這個 render.yaml 使用免付費、短期試營運的主機和資料庫設定。Render 免費 PostgreSQL 於建立後 30 天到期；若長期使用，需另行選擇方案及建立備份政策。免費 Web 也可能休眠。
- 此版本不具備校方身分驗證、電子郵件驗證、找回密碼、完整監控及營運備份程序；公開試營運時請勿填寫敏感個資。正式提供給大量真實學生前，應完成這些功能及安全驗證。

## Render 部署

1. 在自己的 GitHub 帳號建立新的 repository（依使用者選擇可公開程式碼），不要上傳原電腦的 db.sqlite3、.venv 或 .env。
原始 PNG 圖示檔損壞，部署版改用原有的 SVG 網站圖示，未改變課表版面。

2. 解壓此部署包，把內容（src 資料夾、requirements.txt、render.yaml 等）全部放到 repository 根目錄。不要在 GitHub 多套一層空資料夾。
3. Render Dashboard 新增 Blueprint，選擇 repository，確認只使用符合預算的方案再部署。
4. Render 會生成 SECRET_KEY，供應 PostgreSQL 連線字串。build.sh 安裝 Python 套件及彙整 CSS、JS、字型；start.sh 自動遷移資料庫、初始化學期及啟動 Gunicorn。
5. 部署成功後，Render 會顯示 https://...onrender.com。開啟 /register/ 註冊學生帳號並用兩個不同帳號測試課程資料是否隔離。/healthz/ 可驗證資料表存在。
6. 免費資料庫到期前先匯出備份或升級；待學生正式使用前規劃長期主機和資料備援。單一服務執行 migration，若日後擴展多實例須移至單次 pre-deploy 程序。

## 不使用 Blueprint 的手動環境設定

Web service:
- Runtime: Python 3.12
- Build command: bash build.sh
- Start command: bash start.sh
- Health Check Path: /healthz/

Environment:
- DJANGO_PRODUCTION=1
- SECRET_KEY：由 Render 生成，保密
- DATABASE_URL：由 Render PostgreSQL 提供的內部連線字串，保密
- ALLOWED_HOSTS：Render 自動提供 RENDER_EXTERNAL_HOSTNAME；自訂網域時另設逗號分隔的網域。
- 如採用非 Render 的可信任 HTTPS reverse proxy：設定 TRUST_HTTPS_PROXY=1，確保代理會移除並覆寫客戶端的 X-Forwarded-Proto。

## 驗證結果

本次更新以 Django 自動測試確認登入保護、空白新帳號、學生資料隔離、課表、加退選、衝堂檢查、既有選課保存及舊開課停止加選。資料模型不需新增遷移。公開網址以 Render 的實際部署狀態為準。

## 本機測試（不影響 Windows 原專案）

python -m pip install -r requirements.txt
python src/manage.py migrate
python src/manage.py init_student
python src/manage.py runserver

本機開發模式使用 SQLite。雲端正式模式不允許用 SQLite。測試：
python src/manage.py test apps.courses.tests

## 使用說明

首頁、個人帳號、課程管理、行事曆、課表安排、報表統計。學生資料獨立，作業與考試截止日期可在行事曆和首頁查詢。排課仍為週一至週五 08:00–18:00 整點，無推播。管理者與教師介面已移除。

## 選課中心
- 訪客課表已停用；先註冊或登入學生帳號才能使用個人系統。新帳號從空白課表開始。
- 啟動時只初始化學期，不會自動新增開課資料、選課或帳號。
- 過去以 DEMO 或 DEMO- 前綴建立的開課紀錄保留於資料庫，但不開放給新學生加選。已選擇這些課程的學生仍可查看、退選自己的既有紀錄。
- 正式開課清單需由站點維護者取得與核對學校公開開課資料後另外匯入（課程代碼、名稱、分類、學分、學期、班別、教師、教室、星期、上下課時間及名額）。尚未提供開課資料的學期會顯示空白狀態，學生仍可新增自訂課程。
- 學生登入後，於選課中心加選或退選，資料自動同步至課表、行事曆與報表。多個時段的共同開課只計一次學分，與自訂課程互相檢查衝堂。同一課程不得重複加選，並檢查容量。
- 此網站為獨立個人規劃工具，選課結果不會變更校務系統的選課結果。
- 沿用現有資料表；本更新不需新增遷移，保留既有帳號、個人課程和選課。
