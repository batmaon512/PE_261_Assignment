Các công việc cần thực hiện để hoàn thiện spec_latex.txt

Ngày lập và hoàn thiện: 09/11/2026. Đây là danh sách công việc và tiêu chí kiểm soát, không phải nội dung đặc tả thay thế đã được phê duyệt.

## 1. File đích, mục tiêu và nguyên tắc

**File cần hoàn thiện:** `D:\CACMONDAICUONG\HK261\DGHNHT\BTL\spec_latex.txt`.

**Mục tiêu báo cáo:**

- Part I đặc tả hệ thống Edge AI Gateway, mô hình hàng đợi và kế hoạch đánh giá theo các bước của đề bài.
- Part II giữ và hoàn thiện thiết kế hình thức của simulator, đạt mức người khác triển khai mà không phải quyết định thêm hành vi mô hình hoặc hợp đồng tích hợp.
- Nội dung báo cáo, bảng và nhãn sơ đồ bằng tiếng Anh; trao đổi và giải thích công việc bằng tiếng Việt.

**Nguyên tắc bắt buộc:**

1. Lấy nội dung đang có làm nền. Không viết lại phần đúng hoặc bỏ mục cũ chỉ để khớp một bố cục mẫu.
2. Mọi sửa, thêm, dịch, di chuyển, đổi ký hiệu/công thức/hình trong đặc tả cần người dùng duyệt nội dung cụ thể trước khi tích hợp.
3. Duyệt file công việc này không đồng nghĩa duyệt các quyết định thiết kế, bản dịch hay câu chữ chưa trình.
4. Không sử dụng `roadmap.md`, phần trăm phase cũ hoặc `specification/final/simulator_specification.md` làm luồng tích hợp hiện tại.
5. Không sửa PDF đầu vào, code framework, draft cũ hoặc `Document/main.tex` trong nhiệm vụ lập danh sách này.
6. Người hiện thực được chọn tổ chức code/helper/data structures tương đương. Các lựa chọn ảnh hưởng behavior, interface, thời gian, thứ tự event, dữ liệu đo hoặc lỗi phải được đặc tả chốt rõ.

## 2. Căn cứ và hiện trạng tại lúc lập danh sách

| Nguồn | Vai trò |
|---|---|
| `spec_latex.txt` | Nội dung hiện tại và vị trí chính xác của từng phần cần giữ/rà/bổ sung. |
| `Specification_Designer.pdf` | Đặc tả Gateway để đối chiếu dịch vụ, topology, outcomes và giả định. Khi khác với LaTeX, ghi nhận khác biệt; không tự phục hồi nội dung cũ. |
| `specBTLDGHNHT.pdf` | Đặc tả simulator tham chiếu; kiến trúc và các mục nền đã nằm trong LaTeX. |
| `hk261_BKsyspeEvsim.pdf` | Quy trình 10 bước, yêu cầu Phase 1, sáu họ queue và framework DES. |
| `docs_submission/Trang1.jpg` đến `Trang4.jpg` | Các câu hỏi cần được báo cáo hỗ trợ trả lời. |
| `hk261_spe_BKsyspeEvsim/hk261_spe_BKsyspeEvsim/` | Căn cứ API/behavior có thật, phạm vi reuse và phần model cần bổ sung. |
| `AGENTS.md`, phần active của `WORK.md` | Quyền duyệt, mục tiêu bàn giao và trạng thái đã ghi nhận; không thay thế nguồn đặc tả. |

**Snapshot nguồn:** SHA-256 `BB00E177204B4823E3A5A9747C5A65D4E173B1D52E8A81A770AB10EE1CEDC96F`, 841 dòng ở bản đọc dùng hoàn thiện danh sách này. Số dòng bên dưới là mốc tra cứu, không phải phạm vi được phép thay. Luôn kiểm tra lại nội dung trước sửa vì có thể có cập nhật đồng thời.

**Hiện trạng cần giữ đúng:**

- LaTeX đã có Steps 1–5, Step 7 và một mục Queueing Network Model riêng; chưa có Step 6 riêng.
- Snapshot mới đã có nội dung tiếng Anh trong Steps 1–5, Step 7 và mô hình mạng. Công việc ngôn ngữ là rà consistency và approval theo từng mục, không còn mặc định giao dịch lại các đoạn đã có tiếng Anh; cũng không xem có bản dịch là đã hoàn tất mọi kiểm tra.
- Giữ mọi nội dung đã có approval cụ thể và kiểm tra lại approval theo từng gói/quyết định hiện hành trước sửa. Không suy ra trạng thái duyệt chỉ từ ngôn ngữ, nội dung của bản nháp hoặc một snapshot tracking cũ.
- Simulator đã có kiến trúc, ba LP roles, Processing Event, B/K, sáu họ queue, topology, formal transitions, execution paradigms và verification/validation. Các đầu việc dưới hoàn thiện các mục này, không tạo lại từ đầu.
- S2 chọn đúng một nhánh đang được nêu rõ trong LaTeX hiện tại. Khác biệt fork ở draft cũ là vấn đề đối chiếu nguồn, không tự biến thành quyết định mở để thay mô hình hiện tại.

## 3. Cách phân loại công việc và theo dõi

Mỗi đầu việc có thể chứa một hoặc nhiều loại:

- **Giữ/Rà:** có nội dung nền; giữ phần đúng, kiểm tra consistency và completeness.
- **Sắp xếp:** đề xuất vị trí/heading/cross-reference, bảo toàn nghĩa và chờ duyệt trước di chuyển.
- **Bổ sung:** chưa có hoặc chưa đủ contract cho mục tiêu đã chọn.
- **Sửa có căn cứ:** nội dung có bất nhất/công thức/API cần sửa; trình before/after và tác động.

Trạng thái: `Cần làm → Có đề xuất → Chờ quyết định/duyệt → Đã duyệt → Đã tích hợp → Đã kiểm tra`.

Các checkbox chỉ dùng để đánh dấu đầu việc hoàn tất theo tiêu chí riêng. Có đoạn văn bản sẵn không có nghĩa là toàn bộ đầu việc đã xong. Không suy ra tiến độ triển khai code từ số mục đã tick.

## 4. Bố cục đích đề xuất để định vị công việc

Đây là bố cục để thảo luận, chưa phải lệnh di chuyển nội dung.

### Front Matter

Title Page; Abstract; Table of Contents; Terminology and Notation.

### Part I — Target System Specification and Evaluation Plan

1. Step 1 — System Goals and Boundaries.
2. Step 2 — Services and Outcomes.
3. Queueing Network Model and Assumptions — giữ mục nền; thảo luận giữ độc lập hoặc đặt dưới Step 2.
4. Step 3 — Performance Metrics.
5. Step 4 — System and Workload Parameters.
6. Step 5 — Study Factors.
7. Step 6 — Evaluation Technique and Rationale — bổ sung mới.
8. Step 7 — Workload Definition — giữ và hoàn thiện.

### Part II — Simulator Specification for Implementation

1. Architectural Placement, Scope and Framework Integration.
2. Internal Architecture of Queuing Application Entities.
3. Queueing Models and Parameterization — giữ B/K và bảng sáu họ thành nội dung rõ ràng.
4. Job, Event, State and Component Interface Contracts.
5. Source, Process Node, Sink and Processing Event Behaviors.
6. Topological Connections, Network Transfers and Gateway Policies.
7. DES Execution, Time Semantics and Run Lifecycle.
8. Configuration and Input Validation.
9. Sampling, Statistics, Logging and Output Contracts.
10. Reproducibility and Error Handling.
11. Verification, Validation and Implementation Acceptance.

Phụ lục: Framework Evidence; Form Traceability; Analytical References; Decision Register. Các phần này có thể gọn bằng bảng/dẫn chiếu, không lặp nội dung đã có.

## 5. Công việc chung cho toàn tài liệu

### DOC-01 — Cấu trúc, title, abstract và navigation

- [ ] **Loại:** Giữ/Rà + Sắp xếp + Bổ sung.
- **Nền hiện có:** title/abstract ở dòng 29–43 đang tập trung simulator; hai nhóm nội dung chưa được chia bằng Part I/II.
- **Cần làm:** đề xuất title/abstract bao quát Gateway và simulator; chốt hai phần, heading hierarchy, vị trí mô hình mạng, danh mục và cross-references.
- **Đầu ra/hoàn tất:** có bảng mục hiện tại → mục đích đề xuất → lý do; toàn bộ nội dung nền có vị trí, không mất mục B/K/sáu họ/topology/V&V; bố cục cụ thể được duyệt trước tích hợp.

### DOC-02 — Glossary, ký hiệu và đơn vị dùng chung

- [ ] **Loại:** Giữ/Rà + Sửa có căn cứ.
- **Nền hiện có:** ký hiệu ứng dụng ở dòng 289–296; capacity Kᵢ trong Part I; B/K và c trong simulator dòng 590–625.
- **Cần làm:** lập bảng tương ứng job/event/node/LP/server/visit/attempt; total capacity/waiting capacity/calling population/busy servers; λ, µ mỗi server, offered load và utilization; time units và ID conventions.
- **Đầu ra/hoàn tất:** mỗi ký hiệu có một nghĩa trong phạm vi rõ; ký hiệu shorthand của tên queue được giải thích; không tự đổi đồng loạt khi chưa duyệt.

### DOC-03 — Hoàn thiện tiếng Anh và presentation

- [ ] **Loại:** Giữ/Rà + Dịch phần còn thiếu, chờ duyệt.
- **Nền hiện có:** các mục Part I hiện đã có bản tiếng Anh trong snapshot; trạng thái ngôn ngữ và approval phải được kiểm tra riêng theo từng section/gói thay đổi.
- **Cần làm:** inventory theo từng section: ngôn ngữ hiện tại, approval đã có, đoạn còn cần dịch/rà; chuẩn hóa thuật ngữ, bảng, captions và labels. Sửa ký hiệu Markdown `**...**` trong LaTeX nếu còn, theo gói duyệt cụ thể.
- **Đầu ra/hoàn tất:** không dịch lại đoạn đã duyệt không có lý do; bản dịch giữ nghĩa, ký hiệu, xác suất, outcomes và assumptions; mọi đoạn tích hợp có approval truy vết.

## 6. Part I — Công việc trên đặc tả Gateway và kế hoạch đánh giá

### SYS-01 — Step 1

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 46–69: goals và boundaries, hiện đã có bản tiếng Anh.
- **Cần làm/hoàn tất:** Giữ bản hiện tại và mọi phần đã được duyệt; kiểm tra successful-egress boundary tại Completed/Sleep so với terminal loss/cancel ở O1–O5. Phân biệt ranh giới hoàn tất thành công và các điểm job rời hệ thống do thất bại. Chỉ sửa khi có bất nhất cụ thể và được duyệt; không giao dịch lại Step 1.

### SYS-02 — Step 2 và outcomes

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 72–150: D1–D7, time conventions, O1–O7.
- **Cần làm/hoàn tất:** Làm rõ một job kết thúc theo outcome nào, khi nào, precedence và trường hợp retry/escalation/cloud command. Kiểm tra điều kiện D3/O2/O3, deadline và vòng đời job; các quyết định chưa rõ có phương án/impact để duyệt.
- **Điểm cần kiểm tra cụ thể:** Đối chiếu r_v/r_c là retries hay total attempts; dòng 109/112 nói retransmissions, dòng 137 nói attempts. Dòng 343 liên hệ retry exhaustion với O2 cần rà với O2 queue rejection và O3 escalation. Không tự sửa outcome precedence.

### SYS-03 — Queueing Network Model

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 154–296: topology, flow balance, blocking, stability, station mapping, assumptions.
- **Cần làm/hoàn tất:** Giữ exclusive routing hiện tại và đường S4/S5→S3→S6 làm căn cứ đến khi có thay đổi được duyệt. Rà bảng cạnh, Kᵢ gồm waiting/service, đặc biệt K₃ “waiting records” so với total capacity; ghi điều kiện áp dụng phương trình và giới hạn xấp xỉ. Hình/bảng/prose phải khớp.
- **Điểm cần kiểm tra cụ thể:** Rà câu “passes through the network exactly once” tại dòng 232: không nhân bản job không đồng nghĩa không có repeated visits khi có feedback. Phân biệt no-loss/unbounded-retry analytical baseline với DES có capacity, retry limit và deadline.

### SYS-04 — Step 3 / metrics

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 298–315: E2E, loss, goodput và utilization.
- **Cần làm/hoàn tất:** Chốt sample population, numerator/denominator, units và timestamps; xử lý O4/O5 đang được gọi thành công, losses/cancellations/unfinished; phân biệt T_react/T_total/T_loop và offered load/utilization. Đề xuất ba metric cho form mà không xóa metrics khác.
- **Điểm cần kiểm tra cụ thể:** O1 tại dòng 133 gồm decoding loss nhưng mô tả loss ở dòng 307 chỉ nêu overflow; cần thống nhất phạm vi. Không dùng trung bình E2E để chứng minh mọi job thỏa local reaction deadline.

### SYS-05 — Step 4 / parameters

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 317–354: workload/system parameters.
- **Cần làm/hoàn tất:** Tạo data dictionary phân loại constants, configurable parameters và runtime variables; mỗi trường có ý nghĩa/type/unit/range/source/assumption. Chuẩn bị hai ví dụ mỗi loại cho form; baseline chưa có phải ghi chưa có.
- **Điểm cần kiểm tra cụ thể:** Đối chiếu câu p24 kích hoạt alert “to the Cloud” tại dòng 351 với S4 local alert trong topology/service mapping. Các câu nói tham số được đo/ước lượng không chứng minh production measurements đã được cung cấp.

### SYS-06 — Step 5 / study factors

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 356–373: λ, c₂, K₁.
- **Cần làm/hoàn tất:** Với mỗi factor: responses, range, proposed levels, baseline và controlled parameters. Giữ cả ba theo yêu cầu người dùng; không kết luận context-switch overhead khi model không có cơ chế đó. Các giá trị đề xuất và production facts được phân biệt.
- **Điểm cần kiểm tra cụ thể:** Chỉ rõ rho của station nào, offered load hay measured utilization; không gọi rho≥1 là tỷ lệ bận đo được lớn hơn 100%. Phân biệt đổi riêng một factor với đổi cả workload profile để tránh gộp nhiều nguyên nhân vào một kết luận.

### SYS-07 — Bổ sung Step 6

- [ ] **Loại:** Bổ sung section, tái sử dụng rationale đã có.
- **Nền:** Chưa có section Step 6 riêng; DES đã được nêu là phương tiện chính tại dòng 243.
- **Cần làm/hoàn tất:** Soạn Evaluation Technique and Rationale: vì sao DES, analytical reference hỗ trợ gì, measurement thực tế có/không, Gateway→queue network→LP/Event mapping, assumptions và verification/validation approach. Nội dung mới cần duyệt.
- **Điểm cần kiểm tra cụ thể:** Công việc là tập hợp và hoàn thiện rationale thành mục rõ ràng, không khẳng định tài liệu chưa từng lựa chọn DES.

### SYS-08 — Step 7 / workload

- [ ] **Loại:** Giữ/Rà + Bổ sung hoặc Sửa có căn cứ theo kết quả đối chiếu.
- **Nền:** Dòng 375–384: Normal Poisson và Anomaly Storm/MMPP.
- **Cần làm/hoàn tất:** Giữ hai workload đang có; hoàn thiện rates/transition matrix/initial state/burst definition và cách Source thực thi. Làm rõ câu p₂₄,p₂₅ cao >80% theo nghĩa tổng hay từng nhánh để nhất quán routing. Không tự thay MMPP bằng tăng λ.
- **Điểm cần kiểm tra cụ thể:** Rà cả ngưỡng <5% và >80% theo nghĩa từng xác suất hay tổng. Tách workload profile bình thường/storm khỏi thí nghiệm thay λ khi các probabilities khác cần giữ cố định.

Mọi SYS task vẫn cần được kiểm tra theo đầu ra và approval thực tế; bản tiếng Anh hiện có không tự làm toàn bộ task hoàn tất.

## 7. Part II — Công việc hoàn thiện simulator để bàn giao triển khai

### SIM-01 — Architecture, supported scope và framework integration

- [ ] **Loại:** Giữ/Rà + Bổ sung + Sửa phát biểu chưa có căn cứ.
- **Nền:** dòng 388–416; Source/Process/Sink đã có.
- **Cần làm:** chốt capability/exclusions; bảng Gateway requirement → component/policy/measurement; bảng existing API/intended extension/contract/evidence. Rà các cụm “any queuing system”, “arbitrary network” và tuyên bố cùng model chỉ đổi config là chạy tương đương sync/coroutine.
- **Hoàn tất:** người hiện thực biết rõ scope, execution mode và API nào dùng theo contract nào; không phải đoán engine hay model chịu trách nhiệm.

### SIM-02 — B/K và parameterization sáu họ queue

- [ ] **Loại:** Giữ/Rà + Sửa có căn cứ + Bổ sung special cases.
- **Nền:** dòng 586–625; không bỏ phần B/K hoặc bảng sáu họ.
- **Cần làm:** thống nhất total capacity/waiting/population; bảng cấu hình M/M/1, M/M/1/K, M/M/∞, M/M/n/n, M/M/c, M/M/c/K với behavior/constraints; xử lý M/M/∞ không dùng ∞−∞ hoặc số server hữu hạn lớn thay thế. Tách open/finite-source/closed scopes và assumptions của λ(n)=(K−n)λ₀.
- **Hoàn tất:** mỗi cấu hình hợp lệ dẫn tới một behavior xác định; chế độ ngoài scope được ghi rõ thay vì để người triển khai tự thiết kế.

### SIM-03 — Job, Event, state và component interfaces

- [ ] **Loại:** Hoàn thiện nền hiện có + Bổ sung contract đầy đủ.
- **Nền:** Job metadata dòng 502; ARRIVAL/END_SERVICE dòng 718–731; state tuple dòng 713.
- **Cần làm:** định nghĩa Job/Event schemas; sender/receiver, job/visit/service/attempt/correlation IDs, payload types/ownership; bảng mỗi Event gồm trigger, timestamp rule, guards, ordered actions, state change và follow-up. Bổ sung `in_service` identity/completion validity, invariants và các interface giữa component.
- **Hoàn tất:** biết job đang ở đâu, ai được sửa dữ liệu, event nào còn hiệu lực; không hoàn tất/nhả server hai lần. Tên/API mới là proposal cho đến khi duyệt, không mặc định chọn trước.

### SIM-04 — Source LP behavior

- [ ] **Loại:** Giữ/Rà + Bổ sung.
- **Nền:** dòng 489–504: exponential generation, population guard, job creation, send.
- **Cần làm:** first/next arrival, generation event hoặc cơ chế đã chọn, bootstrap, ingress, λ=0, stop/change workload, stale generation và RNG; nguồn mở độc lập completion/ACK. Finite-source nếu giữ cần luật stochastic/release đầy đủ.
- **Hoàn tất:** pseudocode/decision table và sequence/flowchart cho cùng một contract; fixed-input scenario xác định mọi job/event/timestamp được sinh.

### SIM-05 — Process Node LP behavior theo tham số

- [ ] **Loại:** Giữ/Rà + Bổ sung + Sửa notation cần thiết.
- **Nền:** dòng 507–559 và 712–731: admission, FIFO, service pool, completion/promotion/routing.
- **Cần làm:** pre/postconditions cho full/idle/busy/enqueue/start/complete/promote; nhiều server completion độc lập; service token và ownership; FIFO là ordered sequence, không set union; branch conditions đầy đủ; cập nhật measurements theo đúng thứ tự.
- **Hoàn tất:** behavior đủ cả sáu họ; không tuần tự hóa c server; biết cách xử lý duplicate/stale/wrong completion; invariants và expected traces khớp sơ đồ.

### SIM-06 — Sink và terminal outcomes

- [ ] **Loại:** Hoàn thiện nội dung đã có.
- **Nền:** dòng 563–574 hiện chủ yếu nhận completed ARRIVAL, tính W/X và population release.
- **Cần làm:** terminal record cho completed/drop/cancel; unfinished tại horizon được nhận diện riêng; root/job completion theo semantics case; idempotent terminal counting; giải thích release finite-source nếu giữ. Không coi mọi lần rời node là job kết thúc.
- **Hoàn tất:** mọi outcome có đường ghi nhận, reason/time và counting boundary xác định; metrics và conservation dùng đúng population.

### SIM-07 — Network transfers, routing và Gateway policies

- [ ] **Loại:** Giữ/Rà + Bổ sung.
- **Nền:** topology dòng 629–705 và routing dòng 559/730; ví dụ I/O–CPU–Printer–Disk.
- **Cần làm:** giữ ví dụ reference với phạm vi riêng; đặc tả Ni→Nj mang cùng job/visit mới như thế nào, timestamp/link delay, admission tại đích, destination-full policy, merge/feedback/exit. Bảng mapping S1–S6; tách fixed P và policy phụ thuộc job/attempt/ACK/deadline.
- **Hoàn tất:** mỗi cạnh case và mỗi nhánh routing có condition/event/state/measurement rõ; không âm thầm đưa fork hoặc cạnh khác từ draft cũ vào case hiện tại.

### SIM-08 — DES execution và time semantics

- [ ] **Loại:** Giữ/Rà + Sửa phát biểu/sơ đồ + Bổ sung.
- **Nền:** dòng 735–788; phát biểu dual-mode ở dòng 408/739 và `task.send(event)` ở dòng 773.
- **Cần làm:** chốt execution/integration contract theo code thật; virtual clock/LVT, delivery, handler/coroutine responsibilities, service completion scheduling, zero/nonzero delay, equal-time order và deadline boundary. API wait timeout thời gian thực không tự làm timeout mô hình.
- **Hoàn tất:** người hiện thực không phải chọn thêm time/tie policy; sơ đồ phản ánh đúng mức abstraction đã công bố; dual-mode nếu thuộc scope có observable equivalence criterion, không buộc từng suspend/resume giống nhau.

### SIM-09 — Run lifecycle

- [ ] **Loại:** Bổ sung contract riêng.
- **Nền:** có Source/Sink và execution nhưng chưa có vòng đời run đầy đủ.
- **Cần làm:** initial state, LP/bootstrap order, run control, horizon/event đúng biên, stop-generation khác stop-run, drain/no-drain, unfinished jobs, final measurement update, finalization/cleanup/reset và trách nhiệm từng component.
- **Hoàn tất:** biết chính xác điều gì xảy ra trước run, trong run, tại điểm dừng và trước replication kế tiếp. Các quyết định ảnh hưởng mẫu đo phải được duyệt, không tự gán.

### SIM-10 — Configuration and input validation

- [ ] **Loại:** Bổ sung interface/data dictionary.
- **Nền:** có tham số phân tán trong Source/Process/B/K; chưa có một contract input đầy đủ.
- **Cần làm:** nhóm model/workload/run/output; field/type/unit/required-or-default/range/dependencies/errors; chọn rõ interface/format đầu vào nằm trong scope; rules ID/destinations/probability/capacity/distributions/time. Cho cấu hình mẫu có nhãn proposed.
- **Hoàn tất:** đủ dữ liệu dựng model, chạy và xuất kết quả; không để người triển khai tự quyết định giữa các input semantics; không sáng tác defaults để lấp thiếu dữ liệu.

### SIM-11 — Sampling, statistics và metric computation

- [ ] **Loại:** Hoàn thiện Sink/Processing Event và bổ sung measurement contract.
- **Nền:** W/X dòng 570–571; trace tuple dòng 581; metrics Part I.
- **Cần làm:** observations/counters/timestamps theo visit/job; time integrals Q/N/busy; sample window/warm-up/close-at-H; unfinished/zero denominator; snapshot policy; replication aggregation/CI nếu dùng. Tách engine runtime stats khỏi target-system metrics.
- **Hoàn tất:** mỗi metric có nguồn dữ liệu và công thức đúng population/window, có fixed trace tính tay được; M/M/∞ không chia utilization cho vô hạn.

### SIM-12 — Processing Event, logging và output contracts

- [ ] **Loại:** Giữ/Rà + Bổ sung + Sửa cách gọi API.
- **Nền:** dòng 577–583 và các lệnh `ProcessingEvent.create(...)` dòng 721–731.
- **Cần làm:** phân biệt observer/log record với scheduled Event; nêu đây là API có sẵn hay extension. Định nghĩa schema trace/summary/per-job outputs, levels/paths/format, run/seed metadata và ordering; observer không sửa model state hay phát model events ngoài contract.
- **Hoàn tất:** dữ liệu xuất đủ audit/metrics; biết lúc nào ghi gì và lỗi ghi log xử lý thế nào; không tuyên bố log không tốn wall time hoặc API chưa tồn tại là có sẵn.

### SIM-13 — Reproducibility và error handling

- [ ] **Loại:** Bổ sung contract riêng.
- **Nền:** chưa có hợp đồng thống nhất cho seed/streams hoặc valid/invalid run.
- **Cần làm:** source/service/routing RNG streams, seed mapping, sample-consumption policy, reset, reproducibility guarantee; input errors/unknown receiver/event/invalid timestamps/invariant violations/handler exceptions/stale events. Phân biệt model loss hợp lệ với lỗi làm run invalid.
- **Hoàn tất:** cùng inputs/random draws có quan sát theo contract; lỗi không bị log rồi âm thầm coi là kết quả hợp lệ; định nghĩa được stop/ignore/invalid cho từng loại lỗi phù hợp.

### SIM-14 — Đồng bộ diagrams và formal descriptions

- [ ] **Loại:** Giữ/Rà + Bổ sung.
- **Nền:** có architecture/composition/topology/process flow và execution diagrams.
- **Cần làm:** sequence + flowchart cho Source và Process; sequence inter-node; chỉnh hình execution theo SIM-08; giữ tên/conditions/timestamps/IDs nhất quán Event dictionary. Bổ sung decision tables/pseudocode khi sơ đồ/prose chưa đủ rõ.
- **Hoàn tất:** đọc prose/table/equation/pseudocode/diagram dẫn đến cùng behavior; không dùng một trace ví dụ thay cho định nghĩa chung.

## 8. Verification, form và kiểm tra bàn giao

### VAL-01 — Rà analytical references

- [ ] **Nền:** dòng 823–832 có formulas/acceptance threshold.
- **Cần làm:** đủ baseline sáu họ; offered load của Erlang-B so với ρ phần trước; M/M/1/K tại ρ=1; zero-reference tolerance, stability/measurement assumptions; Λ_CPU≈2.0833λ chỉ cho mạng reference và điều kiện tương ứng. Rà 5%/95% như lựa chọn acceptance, không yêu cầu mặc định của đề hoặc observed result.
- **Hoàn tất:** mỗi công thức có symbols, domain, assumptions, expected observable và criterion; không tự tích hợp công thức sửa khi chưa duyệt.

### VAL-02 — Deterministic acceptance scenarios và invariants

- [ ] **Nền:** invariants và conservation ở dòng 805–817.
- **Cần làm:** fixed arrivals/service/routing draws cho one-job, overlapping jobs, full node, c>1, M/M/∞, n/n, routing/feedback, equal time, horizon và retry nếu thuộc scope. Expected state/events/terminal records/metrics; conservation toàn mạng gồm in-flight và mọi terminal category.
- **Hoàn tất:** walkthrough không cần thêm quyết định thiết kế; mỗi requirement/branch có acceptance evidence dự kiến. Đây là kế hoạch/đặc tả kiểm tra, chưa phải test đã chạy.

### VAL-03 — Validation mô hình Gateway

- [ ] **Nền:** assumptions Part I và mục Validation dòng 820–833.
- **Cần làm:** cơ sở cho service/arrival distributions, rates/routing, boundaries và simplifications; dữ liệu thực có/không; tách analytical benchmark của simulator khỏi độ phù hợp của Gateway model với thực tế.
- **Hoàn tất:** biết kết luận nào được dữ liệu/baseline hỗ trợ, phần nào còn là assumption; không gắn nhãn Gateway validated chỉ vì một queue chuẩn khớp công thức.

### SUB-01 — Trả lời form và traceability

- [ ] **Nền:** bốn ảnh form và nội dung hai Part.
- **Cần làm:** Trang1: ba metric/tên/cách đo/good value/scenario; Trang2: hai constants, hai parameters, hai runtime variables; Trang3: factors/responses/ranges/baselines và K₁; Trang4: đủ sáu câu verification. Soạn tiếng Anh, dẫn chiếu đúng mục và dữ liệu simulator.
- **Hoàn tất:** mỗi câu form có nguồn/contract hỗ trợ; mọi giá trị có nguồn hoặc nhãn proposal/unknown, không hư cấu production baseline.

### SUB-02 — Approval, tích hợp và kiểm tra LaTeX/PDF

- [ ] **Nền:** chỉ `spec_latex.txt` là đích.
- **Cần làm:** từng gói before/after + approval; baseline copy/hash; diff đúng phạm vi; kiểm tra hình `queue_network.png`/`image.png` và paths thực tế; cross-references, tables/diagrams, notation; compile working copy và render PDF khi edits sẵn sàng. Đặt tên bài nộp theo đề khi đã có GroupName.
- **Hoàn tất:** chỉ nội dung cụ thể được duyệt được thay; PDF không mất nội dung hoặc có lỗi trình bày; chưa gửi form/nộp file nếu chưa được giao hành động đó.

### SUB-03 — Nghiệm thu bản đặc tả bàn giao implementation

- [ ] **Nền:** tiêu chuẩn người dùng yêu cầu, không phải kết quả đã đạt.
- **Cần làm:** requirement → decision → component/state/event/interface/config/output contract → acceptance scenario; kiểm tra các quyết định trong scope đã duyệt/tích hợp, representations nhất quán và không còn handoff blocker.
- **Hoàn tất:** người khác đọc tài liệu có thể triển khai mà không phải chọn thêm model semantics/integration behavior. Quyền chọn code organization tương đương vẫn được giữ; không suy ra code đã pass từ việc hoàn tất đặc tả.

## 9. Các quyết định cần xử lý, không tự giao cho người triển khai

| ID | Nội dung cần thống nhất/đối chiếu | Ảnh hưởng |
|---|---|---|
| DEC-01 | Bố cục hai Part; giữ Queueing Network Model độc lập hay dưới Step 2; vị trí các mục nền của simulator. | DOC-01, cross-references. |
| DEC-02 | Capacity conventions, K₁/K₂ boundary, K₃ waiting/total; mapping B/K/population/busy. | DOC-02, SYS-03, SIM-02/05/10. |
| DEC-03 | E2E/outcome sample set, timestamps, O1/O2 denominator, incomplete/cancel/drop treatment. | SYS-02/04, SIM-06/11, SUB-01. |
| DEC-04 | ACK ownership/source, attempts/retries, timeout/deadline, resource occupancy, equal-time ACK. | SIM-03/05/07/08 và acceptance. |
| DEC-05 | Supported modes: open/finite-source/closed, optional extensions, execution mode và hợp đồng dual-mode nếu có. | SIM-01/02/04/08. |
| DEC-06 | Poisson/MMPP parameters, branch-probability statements, required config values và nguồn baseline. | SYS-06/08, SIM-04/10/13. |
| DEC-07 | Equal-time/event boundary policy, initial state, stop-generation/drain, horizon, unfinished và reset. | SIM-08/09/11/13, VAL-02. |
| DEC-08 | Schema/interface, seed/stream, output format, observation windows và acceptance criteria trong scope. | SIM-03/10/11/12/13, VAL-01/02. |

Semantics đã rõ trong bản hiện tại không tự trở thành câu hỏi mở chỉ vì draft lịch sử khác. Khi đối chiếu S2/S4/S5, giữ mô hình hiện tại làm căn cứ và trình khác biệt cụ thể nếu cần thay đổi.

## 10. Thứ tự thực hiện theo phụ thuộc nội dung

1. Inventory hiện trạng/approval; DOC-01/02/03 và scope/mapping SIM-01. Giữ phần đã đủ, không tạo lại.
2. Rà Part I, xử lý các definitions ảnh hưởng mô hình; đề xuất Step 6 và workload/config facts còn thiếu.
3. SIM-02/03: parameterization, data/state/interfaces và vocabulary; chốt các quyết định ảnh hưởng behavior.
4. Source/Process/Sink/network; time/execution/lifecycle; diagrams đồng bộ theo cùng contract.
5. Config, measurement/logging/output, randomness/error; analytical/deterministic acceptance và form traceability.
6. Duyệt/tích hợp từng gói, kiểm tra LaTeX/PDF và nghiệm thu toàn bộ handoff. Không tuyên bố ready khi còn quyết định trong scope bị bỏ ngỏ.

Có thể làm phần độc lập song song. Thứ tự trên không khôi phục roadmap theo phase cũ và không thay thế quyền duyệt nội dung.

## 11. Mẫu ghi nhận tiến độ theo đầu việc

| ID | Loại | Trạng thái | Vị trí hiện tại | Đề xuất/decision liên quan | Approval cụ thể | Đã tích hợp | Bằng chứng kiểm tra |
|---|---|---|---|---|---|---|---|
| Ví dụ: SIM-03 | Bổ sung | Chờ duyệt | Job/Event/state | Gói contract revision ... | Chưa | Chưa | Walkthrough dự kiến ... |

Điền theo bằng chứng thực tế và approval cụ thể đã xác minh. Các đầu việc mới không tự được đánh dấu hoàn tất bởi tài liệu này; ghi trạng thái dịch, duyệt, tích hợp và kiểm tra riêng khi chúng khác nhau.

## 12. Mẫu nội dung cho một gói thay đổi gửi duyệt

Mỗi gói chỉ bao gồm một nhóm thay đổi có quan hệ rõ. Dùng mẫu sau để người dùng duyệt được nội dung cụ thể:

| Trường | Nội dung cần ghi |
|---|---|
| Change ID | Ví dụ `CHG-SIM03-01`; liên kết task và decision IDs. |
| Vị trí/bản nguồn | Section, đoạn hiện tại, số dòng đã kiểm tra và snapshot/revision. |
| Nội dung hiện tại | Trích đủ phần cần so sánh, không dùng tóm tắt để che thay đổi nghĩa. |
| Vấn đề | Thiếu/inconsistent/incorrect hoặc yêu cầu trình bày cụ thể. |
| Đề xuất | Câu chữ/bảng/equation/pseudocode/diagram tiếng Anh đủ để tích hợp sau duyệt. |
| Căn cứ | Đề bài, case, source/API, quyết định đã duyệt; ghi rõ phần nào là đề xuất mới. |
| Phương án còn mở | Alternatives và tác động nếu có nhiều semantics hợp lệ; chưa tự chọn. |
| Phụ thuộc/tác động | Sections, event fields, state, config, metrics và diagrams cần cập nhật cùng. |
| Cách kiểm tra | Expected trace/invariants/analytical reference hoặc kiểm tra layout phù hợp thay đổi. |
| Approval | Chỉ rõ người dùng duyệt revision/phạm vi nào; để trống khi chưa có. |
| Kết quả tích hợp | Diff và kiểm tra sau áp dụng; không ghi trước như việc đã hoàn thành. |

## 13. Các đầu ra phải có khi thực hiện danh sách này

1. Mục lục tiếng Anh và bảng mapping mục hiện tại → vị trí dự kiến, bảo toàn nội dung nền.
2. Danh sách decisions đã chốt/còn mở và các gói nội dung cụ thể chờ duyệt.
3. Các hợp đồng simulator hoàn chỉnh, diagrams và cấu hình/output schemas theo phạm vi đã chọn.
4. Câu trả lời form truy vết về các định nghĩa trong báo cáo.
5. Acceptance scenarios và ma trận requirement → approved decision → contract → expected evidence.
6. Sau khi được duyệt: bản LaTeX tích hợp đúng phạm vi, diff/verification record và PDF được kiểm tra trình bày.

Phân biệt việc hoàn tất **file công việc này** với việc hoàn tất **các đầu việc trong file**. Tài liệu này chưa xác nhận code đã triển khai, thí nghiệm đã chạy hoặc Gateway model đã được validation.

**Phạm vi lượt tạo file này:** tạo tài liệu công việc Markdown để người dùng xem. Không sửa `spec_latex.txt`, không áp dụng các thay đổi đề xuất và không tiếp tục tác vụ chép file vào workspace đã bị hủy.
