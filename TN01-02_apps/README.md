# IoT Edge AI Gateway DES Simulator (`TN01-02_apps`)

Bộ mô phỏng sự kiện rời rạc (Discrete-Event Simulation — DES) cho mạng **IoT Edge AI Gateway** gồm 6 trạm xử lý ($S_1$–$S_6$), được xây dựng trên lõi bất đồng bộ `bkitevsim` và hỗ trợ hai chế độ thực thi (`matrix` và `gateway`), mô phỏng đơn lẻ, trực quan hóa phân bố độ trễ, và chạy thực nghiệm hàng loạt **Full Factorial 72 tổ hợp** kèm **4-Way ANOVA**.

---

## 1. Yêu cầu môi trường & Cài đặt

- **Python:** 3.10 trở lên (khuyến nghị 3.10+).
- **Thư viện ngoài duy nhất:** `matplotlib` (dùng cho `visualize.py`, `plot_trace.py` và vẽ biểu đồ trong `experiments.py`). Các thành phần DES, `asyncio`, `json`, `statistics`, `concurrent.futures`, `unittest` đều dùng thư viện chuẩn của Python.

> **Lưu ý quan trọng:** Mọi lệnh dưới đây đều chạy theo module mode (`python -m ...`) từ thư mục **`TN01-02_apps`** và viết trên **một dòng** để tương thích cả **Windows PowerShell**, **CMD** lẫn **Linux/macOS Bash**.

```powershell
cd TN01-02_apps
python -m pip install matplotlib
python -c "import matplotlib, edge_gateway, bkitevsim; print('OK')"
```

---

## 2. Cấu trúc thư mục & Mô tả mã nguồn

```text
TN01-02_apps/
├── bkitevsim/                 # Lõi Discrete-Event Simulation (DES) dùng chung
│   ├── core/
│   │   ├── event.py           # Định nghĩa Event và cấu trúc thông điệp sự kiện
│   │   ├── logical_process.py # Lớp cơ sở LogicalProcess (gửi/nhận event theo virtual time)
│   │   ├── logical_coProcess.py # Coroutine-based LP chạy trên event loop bất đồng bộ
│   │   └── simulation.py      # Điều phối vòng đời mô phỏng trên [0, end_time]
│   ├── dispatchers/
│   │   └── sequential_eventdispatcher.py # Bộ lập lịch tuần tự tách virtual time khỏi wall-clock
│   └── queues/
│       ├── priority_queue.py  # Hàng đợi ưu tiên chuẩn theo timestamp
│       └── ladder_queue.py    # Cấu trúc Ladder Queue tối ưu cho tập sự kiện lớn
│
├── edge_gateway/              # Mô hình mạng IoT Edge AI Gateway & công cụ thực nghiệm
│   ├── models.py              # Dataclass cấu hình hệ thống, Node, Source, Gateway, Job, Stats
│   ├── config_loader.py       # Đọc và validate JSON config (ID, xác suất, capacity, MMPP-2)
│   ├── rng.py                 # Named PRNG streams xác định dựa trên SHA-256(seed, rep, stream)
│   ├── lps/
│   │   ├── base.py            # AbstractProcessLP (M/M/c/K FIFO/LIFO, RunningStats, loss/util)
│   │   └── gateway.py         # Logic 6 trạm Gateway (S1..S6), MMPP-2, retry/timeout, O1..O7
│   ├── runner.py              # CLI chạy 1 lượt mô phỏng, kiểm tra V&V và xuất JSON/JSONL
│   ├── experiments.py         # Batch runner: 72 tổ hợp, 4-Way ANOVA, CI 95%, CSV & 6 biểu đồ
│   ├── visualize.py           # CLI vẽ phân bố tần suất wait, service, response time theo node
│   └── plot_trace.py          # CLI vẽ số lượng job trong hàng đợi (queue), service và tổng toàn trạm theo thời gian
│
├── configs/                   # Tệp cấu hình JSON mẫu và V&V
│   ├── sample_config.json     # Cấu hình mẫu chế độ Gateway
│   ├── verify_gateway.json    # Cấu hình kiểm chứng trace xác định
│   └── val_case1.json .. val_case4.json # 4 kịch bản Validation đối chiếu giải tích (H=10000 s)
│
├── tests/                     # Bộ kiểm thử đơn vị và tích hợp (unittest)
│   ├── test_phase0.py         # Kiểm thử lõi DES, dispatcher và bất biến thời gian
│   ├── test_phase1_vv.py      # Kiểm thử V&V pha 1 (conservation, causality, state invariants)
│   ├── test_phase2_gateway.py # Kiểm thử đối chiếu giải tích M/M/c, BCMP, retry & Gateway
│   └── test_walkthrough_h5.py # Kiểm thử walkthrough xác định ở H = 5 s
│
└── output/                    # Thư mục lưu kết quả chạy đơn và batch experiments
    └── experiments_sample/    # Kết quả mẫu chạy sẵn đủ 72 tổ hợp (360 lượt, H=10000 s): JSON, 3 CSV, 6 biểu đồ
```

---

## 3. Hướng dẫn chạy mô phỏng đơn lẻ (`runner.py`)

Chạy một cấu hình mặc định (output ghi vào thư mục khai báo trong `run.output_dir` của JSON):

```powershell
python -m edge_gateway.runner configs/sample_config.json
```

Ghi output sang thư mục riêng và bật ghi đầy đủ `trace.jsonl`:

```powershell
python -m edge_gateway.runner configs/sample_config.json -o output/my_baseline --trace
```

Tắt `node_samples.json` để giảm bộ nhớ/dung lượng đĩa khi chỉ cần `summary.json`:

```powershell
python -m edge_gateway.runner configs/sample_config.json -o output/my_fast_run --no-node-samples
```

Chạy một kịch bản Validation (ví dụ `val_case1.json`):

```powershell
python -m edge_gateway.runner configs/val_case1.json -o output/val_case1 --no-node-samples
```

---

## 4. Trực quan hóa kết quả (`visualize.py` & `plot_trace.py`)

### 4.1. Phân bố độ trễ theo trạm (`visualize.py`)

Yêu cầu thư mục chạy phải có tệp `node_samples.json` (không dùng `--no-node-samples` ở bước chạy).

Vẽ toàn bộ biểu đồ `wait`, `service`, `response` cho mọi trạm:

```powershell
python -m edge_gateway.visualize output/my_baseline --all --metric all
```

Chỉ vẽ `response` time của trạm $S_2$ (Edge AI) và $S_5$ (Valve) vào thư mục tùy chọn:

```powershell
python -m edge_gateway.visualize output/my_baseline --nodes 2 5 --metric response -o output/my_baseline/plots
```

### 4.2. Số lượng job trong hàng đợi (queue), service và tổng toàn trạm theo thời gian (`plot_trace.py`)

Yêu cầu thư mục chạy có `trace.jsonl` (bật `--trace` khi chạy `runner.py`) và `summary.json`. Script tái dựng chuỗi thời gian cho từng trạm và xuất riêng mỗi trạm một ảnh bố cục 1×3 (`In Queue`, `In Service`, `Total in Station: Queue + Service`, kèm đường trung bình `Mean`) vào `<run_dir>/plots/node_<id>_queue_service.png`.

Vẽ cho toàn bộ các trạm:

```powershell
python -m edge_gateway.plot_trace output/verify_gateway
```

Chỉ vẽ riêng trạm $S_2$ và $S_5$ vào thư mục tùy chọn:

```powershell
python -m edge_gateway.plot_trace output/verify_gateway --nodes 2 5 -o output/verify_gateway/plots
```

---

## 5. Chạy thực nghiệm hàng loạt 72 tổ hợp & 4-Way ANOVA (`experiments.py`)

Script `edge_gateway.experiments` tự động sinh:
- **22 lát cắt đặt tên** (`baseline`, `factor1_c2`, `factor2_k5`, `factor3_cloud`, `storm_mmpp2`, `storm_factor1_c2`, `storm_factor2_k5`, `storm_factor3_cloud`).
- **72 tổ hợp Full Factorial** (`factorial_72`: $2\text{ Workload} \times 3\,c_2 \times 4\,K_5 \times 3\text{ Cloud}$).
- Nhờ **khử trùng lặp cấu hình**, tổng số lượt thực thi thực tế là **$72 \times r$** (mặc định $r = 5 \Rightarrow \mathbf{360}$ lượt chạy) bằng `ProcessPoolExecutor`.

### Lưu ý quan trọng về thời gian chạy (Wall-clock time) & Kết quả mẫu có sẵn

Chạy toàn bộ **360 lượt** ở horizon chuẩn $H = 10000\;\text{s}$ tốn khoảng **~30 phút** trên máy có **12+ luồng CPU** (~16–20 s/lượt cho tải Nominal; ~30–40 s/lượt cho tải Storm MMPP-2 do số lượng sự kiện và retry gấp đôi). Trên máy ít core hơn, thời gian tăng gần tỷ lệ nghịch (ví dụ ~45 phút với 8 luồng, ~1,2–1,5 giờ với 4 luồng).

> **Xem nhanh kết quả đã chạy sẵn (không cần chờ chạy lại 30+ phút):** Toàn bộ kết quả mẫu của đợt chạy đầy đủ **72 tổ hợp × 5 replication = 360 lượt** ($H = 10000\;\text{s}$, `seed = 42`) đã được lưu sẵn tại **`output/experiments_sample/`**, bao gồm `experiments_summary.json`, `experiments_summary.csv`, `experiments_factorial_72.csv`, `experiments_anova.csv` và đầy đủ 6 biểu đồ trong `output/experiments_sample/plots/`. Người đọc/kiểm tra có thể mở xem và đối chiếu trực tiếp tại thư mục này thay vì chạy lại toàn bộ batch.

**Lệnh chạy đầy đủ như trong báo cáo (360 lượt, ~30 phút trên 12 luồng):**

```powershell
python -m edge_gateway.experiments --replications 5 -H 10000 --seed 42 --output-dir output/experiments
```

**Lệnh chạy thử nhanh (~vài giây) để kiểm tra trước:**

```powershell
python -m edge_gateway.experiments -r 2 -H 1000 --seed 42 --scenarios baseline factor2_k5 storm_mmpp2 --output-dir output/experiments_quick
```

**Tùy chọn giới hạn số tiến trình song song** (ví dụ máy yếu hoặc muốn chừa CPU cho tác vụ khác):

```powershell
python -m edge_gateway.experiments --replications 5 -H 10000 --seed 42 --workers 4 --output-dir output/experiments
```

Các giá trị `--scenarios` hợp lệ: `baseline`, `factor1_c2`, `factor2_k5`, `factor3_cloud`, `storm_mmpp2`, `storm_factor1_c2`, `storm_factor2_k5`, `storm_factor3_cloud`, `factorial_72`.

---

## 6. Ý nghĩa các tệp Output

### Output của chạy đơn (`runner.py`)
- `summary.json`: Cấu hình đã validate, thống kê Source/Node/Sink (`throughput`, `goodput`, `P(O1..O7)`, `T_react`, `T_total`, `T_loop`, `cmd_stats`, `node_stats`) và 3 cờ kiểm chứng (`causality_ok`, `conservation_ok`, `state_invariants_ok`).
- `jobs.jsonl`: Chi tiết vòng đời và outcome của từng job.
- `trace.jsonl`: Nhật ký toàn bộ sự kiện theo virtual time (khi bật `--trace`); đầu vào cho `plot_trace.py`.
- `node_samples.json`: Mẫu `wait`, `service`, `response` theo từng node để `visualize.py` vẽ biểu đồ.
- `plots/node_<id>_*.png`: Biểu đồ độ trễ (`visualize.py`) và chuỗi thời gian số lượng job trong hàng đợi/service/tổng toàn trạm (`plot_trace.py`) theo từng node.

### Output của batch experiments (`experiments.py`)
- `experiments_summary.json`: Thông tin cấu hình chạy, `workers`, `wall_time_sec`, `wall_time_min`, `sim_wall_time_sec`, `cumulative_cpu_time_sec`, kết quả mean $\pm$ CI 95% của 94 dòng kịch bản và bảng **4-Way ANOVA**.
- `experiments_summary.csv`: Bảng tổng hợp cho toàn bộ 94 dòng kịch bản.
- `experiments_factorial_72.csv`: Bảng 72 tổ hợp kèm cột nhân tố (`workload`, `c2`, `mu2`, `K5`, `cloud`, `mu6`, `p66`).
- `experiments_anova.csv`: Bảng phân bổ phương sai 4-Way ANOVA (`df`, `ss`, `ms`, `pct_var`, `f_stat`) cho 7 metric (`goodput`, `P_O7`, `T_react_mean`, `T_total_mean`, `T_loop_mean`, `loss_S5`, `cmd_success_rate`).
- `plots/*.png`: 6 biểu đồ gồm `factor1_c2_scaling.png`, `factor2_k5_tradeoff.png`, `factor3_cloud_treact_vs_tloop.png`, `workload_nominal_vs_storm.png`, `interaction_storm_factors.png`, `factorial_anova_heatmap.png`.

---

## 7. Chạy kiểm thử (`tests/`)

Chạy bộ test nhanh (khoảng 5–10 giây):

```powershell
python -m unittest tests.test_phase0 tests.test_phase2_gateway tests.test_walkthrough_h5 -q
```

Chạy toàn bộ bộ test (bao gồm cả `test_phase1_vv.py` kiểm chứng nhiều replication):

```powershell
python -m unittest discover -s tests -v
```
