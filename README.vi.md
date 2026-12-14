# KITSU DOCKER — Trình Khởi Chạy Pipeline Sci-Fi Dạng Stream Deck

[English](README.md) | **Tiếng Việt**

> **Phiên bản:** `1.35` | **Nền tảng:** Windows, macOS, Linux (`Python 3 + PySide6`) | **Giấy phép:** [MIT License](LICENSE)

**KITSU DOCKER** là **bảng điều khiển Stream Deck phong cách Sci-Fi** siêu nhanh, cô lập lỗi hoàn toàn và đa nền tảng, hợp nhất toàn bộ **8 công cụ VFX pipeline của VIBE_CODE** cùng kiến trúc khởi chạy 3 tầng, kéo giãn tự do 8 hướng, icon vector sắc nét và trọn bộ 5 nâng cấp Pro (`#1`–`#5`).

---

## Tính năng nổi bật

- **Cô lập tiến trình (Zero-Freeze / Zero-Crash)**: Mọi ứng dụng chạy trong tiến trình OS tách biệt hoàn toàn (`DETACHED_PROCESS` trên Windows, `start_new_session=True` trên macOS/Linux).
- **Kiến trúc Khởi chạy Siêu tốc 3 Tầng**:
  1. **Tầng 1 — Focus / IPC Wake tức thì (`< 10 ms`)**: Tự động đưa cửa sổ đang chạy lên trên thay vì mở trùng (`Shift+Click` để mở thêm cửa sổ mới).
  2. **Tầng 2 — Hyper-Warm Standby Pool (`~80–150 ms`)**: Tiến trình `Python + PySide6` chờ sẵn trong RAM giúp khởi chạy các tool PySide6 qua localhost trong `< 1 ms`.
  3. **Tầng 3 — Direct Spawn không qua shell**: Gọi trực tiếp `pythonw.exe` / `.venv` kèm bootstrap `PythonLibs` vào `sys.path`.
- **Đủ 8 công cụ VIBE_CODE Pipeline**:
  - `KPM HUB`, `DATA SYNC`, `FEEDBACK`, `RENDER+`, `NUKE FARM`, `EXR MEDIA`, `COLLECT`, `AUTOWRITE`.
- **5 Nâng cấp Pro v1.01 (#1–#5)**:
  - **#1 Kéo-thả file trực tiếp vào nút**: Thả `.nk` / `.nknc` / `.nkind` / `.exr` / `.mov` hoặc thư mục để mở thẳng trong tool tương ứng.
  - **#2 Phím tắt triệu hồi toàn cục (`Ctrl+Alt+K`)**: Win32 `RegisterHotKey` + CLI `--summon` IPC.
  - **#3 Đa trang (Multi-Page) & Nút Macro 1-Click**: Chuyển trang `KITSU CORE` / `DCC & MACROS` bằng phím `1..9` hoặc cuộn chuột.
  - **#4 Thanh Telemetry Hệ thống Trực tiếp**: Hiển thị `CPU % • RAM % • GPU %` theo thời gian thực.
  - **#5 Companion HTTP API & HTML5 Web Deck (`127.0.0.1:47900`)**: Điều khiển từ xa qua điện thoại/máy tính bảng hoặc script (`GET /api/status`, `POST /api/launch/<app_id>`, `POST /api/stop/<app_id>`, `POST /api/page/<index_or_name>`).

---

## Khởi chạy nhanh

- **Windows (Không hiện cửa sổ console):** Nhấp đúp `KITSU_DOCKER.vbs` (hoặc chạy `KITSU_DOCKER.bat`).
- **macOS / Linux:** Chạy `./KITSU_DOCKER.command` hoặc `./KITSU_DOCKER.sh`.
- **Chạy kiểm thử tự động:**
  ```powershell
  & "C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU-PROJECT-manager\KPM 1.0\Python313\python.exe" -u "tests\test_kitsu_docker.py"
  ```

---

## My Modification update

- [26-12-14]
  - **Version 1.35:** Đổi tên `JKRENDER+` / `TRender+` thành **`RENDER+`** đồng bộ từ `KITSU DOCKER` (`app_registry.py`, tự migrate `config.py`) tới toàn bộ dự án `JKrender/` (`TRender.py`, `trender_ui_plus.py`, `TRender_NukeIntegration.py`, `run_app.py`, `README.md`, `README.vi.md`, `INSTALL.txt`, `RENDER+.bat`), toàn bộ bộ manual HTML (`docs/manual/*.html` — giữ nguyên mục credit & link của cố tác giả Jan Kanta), `Kitsu-Data-tools2.0` và `KPM 1.0`; đồng thời đổi icon sang biểu tượng **Khung Render + Play + 3 Chunk Bars** trong cả `icons.py` và `TRender.make_icon()`.
  - **Version 1.34:** Nâng cấp `Liquid Glass` lên **Glossy Crystal 3D** (khối icon pha lê trong suốt 2 lớp vách vát, điểm lóe sáng specular và vệt tán sắc lăng kính) cùng **hiệu ứng bấm thụt công tắc cơ 4 lớp** (`QVariantAnimation` `75ms` lún xuống / `135ms` `OutBack` bật nảy với hốc công tắc tối, co phối cảnh `0.948×`, lún `+2.8px`, bóng lõm bên trong và lóe viền tiếp điểm) cho mọi theme + trạng thái `:pressed` trên header (`22/22` tests OK).
  - **Version 1.33:** Làm lại `Liquid Glass` thành **Liquid Glass (Dark Smoked)** đúng theo ảnh mẫu kính khói tối: vỏ và card kính khói xuyên thấu có sheen phản quang, ánh caustic màu app ở góc dưới-phải, viền specular 3D và khối icon kính bóng 3D (`21/21` tests OK).
  - **Version 1.32:** Bổ sung 2 giao diện vật liệu mới cho **KITSU DOCKER**: **Liquid Glass (Iridescent)** (`style_mode="liquid_glass"` — kính mờ xuyên thấu tán sắc tím/xanh/hồng, viền specular bóng và tab pill `#7C5CFC`) và **Deep Teal Neumorph** (`style_mode="deep_teal_neumorph"` — hiệu ứng Neumorphism nổi/lõm 2 nguồn sáng trên bảng màu `#0B3037` ↔ `#134E5E` Deep Teal Silk, viền sáng mảnh mép trên và accent `#5CE1E6`), tích hợp đầy đủ vào `ThemeStudioDialog`, `SettingsDialog` và unit test (`21/21 OK`).
- [26-12-07]
  - **Version 1.31:** Thêm **Theme & Color Studio** trung tâm (`theme_sync.py`, `theme_studio_dialog.py`, nút `🎨` trên header + menu chuột phải) cho phép tùy chỉnh tự do mọi mã màu bằng bảng màu & `#RRGGBB` (nền, ô nhập chìm, nút bấm, viền, màu nhấn tự cân tương phản, chữ, trạng thái), xem trước trực tiếp, lưu preset + Import/Export JSON, và đồng bộ tức thì qua `~/.kitsu_docker/shared_theme.json` tới `KITSU DOCKER`, HTML5 Web Deck và toàn bộ 8 plugins (`QFileSystemWatcher` hot-reload); đồng thời chuyển các ô nhập liệu (`COPY FROM`, `PASTE TO`, `Filter shots...`) sang màu chìm (`#111216`) và sửa lỗi nền đè `QCheckBox`/`QLabel` trong `QGroupBox`.
  - **Version 1.30:** Nâng cấp toàn bộ giao diện **KITSU DOCKER** và **8 công cụ VIBE_CODE pipeline** sang phong cách **Score Studio (Pro Dark)** đồng nhất (nền `#18191D`, header/panel `#202227`, card `#23262D` viền hairline `1px` `#2E3138`, nút/pill active vàng `#F3C669`, selection `#0A84FF`, vùng kéo-thả dashed teal `#49C5B6`, scrollbar mảnh `6px`): đặt `score_studio` làm theme mặc định trong `themes.py`/`config.py` (tự động nâng cấp từ theme cũ và giữ nguyên 5 preset Sci-Fi cũ trong Settings), thiết kế lại keycap bo tròn + squircle icon trong `DeckButton`, đồng bộ `DockerWindow`, HTML5 Web Deck (`companion_server.py`) và cả 8 plugins (`Kitsu-Feedback`, `Kitsu-Data-tools2.0`, `JKrender+`, `NUKE RENDER MANAGER`, `autoMedia`, `autocollect`, `autowrite`, `KPM 1.0`).

- [26-12-05]
  - **Version 1.21:** Đại tu trải nghiệm mượt hơn, xịn hơn, tiện dụng hơn: sửa lỗi cache `ResponsiveDeckGrid.resizeEvent`, cache `QPainterPath` của `DeckButton`, nâng cấp Hyper-Warm Pool lên 2 slot song song (chỉnh `1–3`), thêm hiệu ứng nhấn nút vật lý + badge `×N`, thanh Toast thông báo nổi trong HUD, bảng tìm kiếm nhanh `Command Palette` (`Ctrl+K` / `/`), kéo-thả sắp xếp nút (`Ctrl+Drag`), hộp thoại `Edit Button...` cho từng nút, chế độ `Auto-Hide Edge Drawer` tự thu sát mép màn hình, tùy chọn `Start with Windows`, và nâng cấp HTML5 Web Deck thêm Kitsu SSO + nút Sync/Stop.
  - **Version 1.20:** Thêm hệ thống tự động nhận diện thư mục `Plugins/` (`plugin_loader.py` + `Plugins/README.txt`): chỉ cần copy app (như `DavinciToAE`, `Nuke Graph`...) vào `Plugins/` là tự nhận file chạy (`.bat`/`.sh`/`.py`/`.exe`/`.venv`), hỗ trợ `plugin.json` tùy biến, vẽ icon ảnh thật (`icon.png`/`icon.ico`), gộp thẳng vào trang `KITSU CORE`, tự override app built-in khi mang sang máy khác, tự động hot-reload bằng `QFileSystemWatcher`, thêm `Open Plugins Folder` / `Rescan Plugins` vào menu và bộ test (`test_plugin_loader.py`).
- [26-12-03]
  - **Version 1.14:** Tự động tắt instance cũ chạy ngầm và khởi chạy bản mới khi mở `KITSU_DOCKER.bat`/`.vbs` (kiểm tra `version` trong IPC `main.py`), đồng thời hiển thị đúng dấu `&` trên menu `Lock Position & Size` và `Info & Changelog...`.
  - **Version 1.13:** Sửa lỗi `Data Kitsu Tools` bỏ qua SSO khi chưa có `session.json`, giữ đúng URL gốc cho `KPM HUB` `getRemoteUrl()`, tách cache key theo từng user kèm tự dọn cache quá hạn (7 ngày / 200 MB), thêm Tooltip thống kê Edge Cache trực tiếp trên nút Kitsu, thêm nút `Check Health` trong Settings -> Apps & Macros, đồng bộ đổi Active Project realtime sang `Kitsu-Feedback`, và bổ sung E2E test.
  - **Version 1.12:** Hiển thị rõ nút `Login Kitsu` luôn trên thanh tiêu đề và thêm `Kitsu SSO Login / Account...`, `Force Sync Kitsu Cache`, `Logout Kitsu` vào cả menu chuột phải lẫn menu khay hệ thống; đồng thời sửa lỗi `NameError: kitsu_cfg` trong `Kitsu-Data-tools2.0/data_kitsu_tools.py` để nút `DATA SYNC` mở bình thường.
  - **Version 1.11:** Tích hợp **Kitsu SSO tập trung & Local Edge Cache Gateway** (`kitsu_auth.py`, `kitsu_gateway.py`, `kitsu_sync.py`, `kitsu_login_dialog.py`): lưu đăng nhập vĩnh viễn mã hóa DPAPI kèm nút Logout, chọn nhanh Active Project & Force Sync trên dock, cache 3 tầng (L1 RAM + L2 SQLite WAL + Thumbnail Disk Cache), Stale-While-Revalidate, Singleflight gộp request trùng, passthrough multipart upload, Write-Through Invalidation, sửa wake IPC kèm token cho `Kitsu-Feedback`, và nối adapter an toàn vào cả 4 plugin (`Kitsu-Feedback v1.10`, `Kitsu-Data-tools2.0`, `JKrender+`, `KPM HUB`).
  - **Version 1.10:** Thêm chấm tròn xanh lá ở góc dưới phải icon plugin khi đang chạy, đồng thời tăng tốc phản hồi UI gấp 100× nhờ cache `QPixmap` HiDPI cho icon, cache cỡ chữ, tooltip 90 ms không khựng khi lướt chuột, khởi chạy app bất đồng bộ ngoài luồng UI, tối ưu vẽ khung HUD và lọc quét tiến trình OS nhẹ hơn 95%.
- [26-12-02]
  - **Version 1.05:** Thêm nút `Info & Changelog` (`i`) trên thanh tiêu đề, menu chuột phải và khay hệ thống với 2 tab `About me` (thông tin liên hệ Thomas Thinh Vu, mã QR Binance, copy ví BSC, phiên bản hiện tại) và `Change log` tương tự Data Kitsu Tools.
  - **Version 1.04:** Sửa lỗi không mở được `KPM HUB` do `PRISM_LIBS` trỏ nhầm vào `PythonLibs` và `prism_tray` IPC chặn khởi chạy (kèm tự động migrate config cũ), đồng thời thêm khung chỉnh sửa đường dẫn & runtime của từng app (`Label`, `Subtitle`, `Script/Target`, `Working Dir`, `Python Exe`, `Runtime Mode`) trong Settings -> Apps & Macros.
  - **Version 1.03:** Tối ưu độ mượt khi kéo chỉnh kích thước bằng cache `(cols, rows)` trong `ResponsiveDeckGrid.relayout()`, tự động lưu vị trí & kích thước cửa sổ ngay sau khi di chuyển/resize, hiện tooltip tên plugin tức thì khi rê chuột, tự thu nhỏ cỡ chữ nút khi hẹp để đọc rõ không bị cắt chữ, và hiển thị đúng dấu `&` trên nút `DCC & MACROS`.
  - **Version 1.02:** Sửa lỗi vỡ giao diện & mất thao tác khi kéo qua màn hình khác độ phân giải/DPI bằng native OS `startSystemMove`/`startSystemResize`, `PassThrough` High-DPI policy, vẽ opacity qua `QPainter` alpha (bỏ xung đột `WS_EX_LAYERED`), tự làm mới `QBackingStore` & kẹp kích thước khi `screenChanged`/`DevicePixelRatioChange`, hỗ trợ `Alt + Drag` ở mọi vị trí và ẩn header theo nấc độ rộng.
  - **Version 1.01:** Phát hành hoàn chỉnh KITSU DOCKER với đủ 8 công cụ VIBE_CODE, engine khởi chạy 3 tầng (`warm_worker.py`), giao diện HUD kéo giãn 8 hướng, 5 chủ đề Sci-Fi, icon vector `QPainterPath`, và toàn bộ 5 nâng cấp Pro (#1 Kéo-thả file, #2 Phím tắt `Ctrl+Alt+K`, #3 Đa trang & Macro, #4 Telemetry HUD, #5 Companion HTTP API & HTML5 Web Deck).

## Giấy phép

Dự án được phát hành theo giấy phép [MIT License](LICENSE).
