# Đặc tả yêu cầu phần mềm MiniShop API Lab

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản SRS | 1.0 |
| Phiên bản đối tượng kiểm thử | MiniShop API 1.0.0, baseline triển khai `73ab7c5`, bộ dữ liệu `lab-v1` |
| Nguồn yêu cầu | [Kế hoạch triển khai MiniShop v1.0](../MiniShop_API_Lab_Implementation_Plan_v1.0.md) |
| Hợp đồng giao diện | OpenAPI xuất từ `GET /openapi.json` trên bản dựng đang kiểm thử |
| Mục đích | Làm cơ sở kiểm thử (*test basis*) cho phân tích, thiết kế và truy vết kiểm thử |

## 1. Mục tiêu và phạm vi

MiniShop là backend thực hành API cho học viên, gồm danh mục sản phẩm, khách hàng, giỏ và đơn hàng. Học viên gọi API qua Swagger UI hoặc HTTP client. Giảng viên cấp dữ liệu mẫu và kiểm tra kết quả của 10 thao tác độc lập hoặc ba chuỗi bốn request. Người vận hành quản lý Compose project, migration, quyền cơ sở dữ liệu, sao lưu và reset lab.

Phạm vi phiên bản này gồm 10 operation nghiệp vụ, các giao diện vận hành và CI. Thanh toán, tồn kho, vận chuyển, tài khoản người dùng và sửa catalog qua API nằm ngoài phạm vi. Bản triển khai sử dụng Python 3.12, FastAPI, Alembic, PostgreSQL 17 và Docker Compose. Mỗi lab có Compose project và volume riêng.

Các bảng tại mục 2–6 đặc tả yêu cầu và kết quả có thể kiểm chứng. Mục 7 hướng dẫn suy ra điều kiện kiểm thử và liên kết tới ca hiện có. Cách dùng SRS làm *test basis*, tiêu chí chấp nhận và truy vết dựa trên [ISTQB CTFL v4.0.1, mục 1.4.1, 1.4.4, 4.2, 4.5.2 và 5.1.3](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf).

## 2. Hợp đồng chung

ID nghiệp vụ xuất hiện dưới dạng chuỗi UUID. Mọi path trong bảng chức năng và các bài thực hành dùng tiền tố `/api/v1`. Mỗi request mẫu dùng UUID thật lấy từ `id` trong [manifest lab-v1](../app/fixtures/lab-v1.json). Alias như `MUG` hoặc `CHAIN_A_CART` dùng để tìm dữ liệu trong manifest.

| ID | Yêu cầu | Tiêu chí chấp nhận |
| --- | --- | --- |
| API-01 | API phải dùng JSON và tên trường camelCase theo schema công khai. Máy chủ phải sinh UUID cho tài nguyên mới và ghi thời gian theo ISO 8601 UTC. | Response có đủ trường theo bảng schema. Giá trị `cancelledAt` được phép `null` theo trạng thái đơn. Với POST tạo tài nguyên, mã là 201 và `Location` trỏ tới đúng tài nguyên trên cùng origin. GET tại `Location` trả về representation đã lưu. |
| API-02 | Các thao tác nhận JSON body phải kiểm tra trường bắt buộc, kiểu, giới hạn và trường dư. Các UUID đầu vào phải được kiểm tra trước quy tắc nghiệp vụ. | Payload sai cú pháp, encoding JSON không hợp lệ, UUID sai, trường thiếu, trường dư hoặc giá trị không hợp lệ trả 422 `VALIDATION_ERROR`. `error.details` chứa vị trí lỗi khi xác định được, ví dụ `["body","quantity"]`. Các request bị từ chối giữ nguyên dữ liệu nghiệp vụ. |
| API-03 | Lỗi nghiệp vụ phải theo cấu trúc `{"error":{"code":"…","message":"…","details":[]}}`. Lỗi nội bộ và nhật ký vận hành phải bảo vệ dữ liệu nhạy cảm. | UUID hợp lệ nhưng thiếu tài nguyên trả 404 với mã theo loại tài nguyên. Xung đột trả 409 với mã tương ứng. Lỗi bất ngờ trả 500 `INTERNAL_ERROR`, thông báo chung và UUID trong header `X-Request-ID` để đối chiếu log. Response 500 không chứa truy vấn SQL, secret hoặc stack trace. Log request và lỗi email trùng không chứa email, JSON body hoặc header `Authorization`. |
| API-04 | OpenAPI runtime phải mô tả đúng 10 operation nghiệp vụ với `operationId` duy nhất, schema, lỗi và ví dụ theo fixture. Nhóm tag lần lượt là Products, Customers, Carts và Orders. Swagger UI phải dùng cùng origin với API. | `/openapi.json` hợp lệ, đủ cả 10 operation trong mục 3. Health endpoint nằm ngoài contract giảng dạy. `/docs` tải JS/CSS từ `/static/swagger/`. Thao tác **Try it out** với `GET /products?sku=MUG-01` trả 200 và hiển thị Mini Shop Mug. |

### 2.1. Schema công khai

Các trường liệt kê dưới đây đều bắt buộc trong representation tương ứng. Chỉ `Order.cancelledAt` chấp nhận `null` trong các schema nghiệp vụ này.

| Schema | Trường và kiểu |
| --- | --- |
| Product | `productId` UUID, `sku` chuỗi 1–40 ký tự, `name` chuỗi 1–100 ký tự, `unitPrice` số nguyên dương, `currency` = `VND`. |
| ProductList | `items` mảng Product, `total` số nguyên không âm bằng số phần tử trả về. |
| Customer | `customerId` UUID, `name` chuỗi 1–100 ký tự, `email` chuỗi email đã chuẩn hóa, `createdAt` datetime UTC. |
| Cart | `cartId` và `customerId` UUID, `status` = `OPEN` hoặc `CHECKED_OUT`, `items` mảng CartItem, `totalAmount` số nguyên không âm, `currency` = `VND`, `createdAt` datetime UTC. |
| CartItem | `productId` UUID, `sku` chuỗi 1–40 ký tự, `name` chuỗi 1–100 ký tự, `quantity` số nguyên 1–99, `unitPrice` và `lineTotal` số nguyên dương. |
| Order | `orderId`, `cartId` và `customerId` UUID, `status` = `PLACED` hoặc `CANCELLED`, `items` mảng OrderItem, `totalAmount` số nguyên dương, `currency` = `VND`, `createdAt` datetime UTC và `cancelledAt` datetime UTC hoặc `null`. |
| OrderItem | Các trường cùng kiểu với CartItem. Tên, SKU, số lượng và đơn giá phản ánh snapshot đã lưu khi checkout. |
| ErrorEnvelope | `error.code` và `error.message` là chuỗi. `error.details` là mảng có thể rỗng. Mỗi chi tiết validation có `location` là mảng chuỗi hoặc chỉ số và `message` là chuỗi. |

## 3. Yêu cầu chức năng

| ID | Method, path và operationId | Dữ liệu và tiêu chí chấp nhận |
| --- | --- | --- |
| FR-01 | `GET /products` · `listProducts` | Bỏ `sku` → 200 với toàn bộ catalog, theo SKU tăng dần. Có `sku` → trim, viết hoa rồi đối sánh chính xác. SKU chuẩn hóa dài 1–40 ký tự. `  mug-01  ` trả đúng MUG. SKU đúng độ dài nhưng không khớp → 200 `{"items":[],"total":0}`. Chuỗi rỗng sau trim, quá giới hạn hoặc chứa ký tự NUL → 422. |
| FR-02 | `GET /products/{productId}` · `getProduct` | UUID của NOTE → 200 Product, `NOTE-01`, 45.000 VND. UUID hợp lệ không tồn tại → 404 `PRODUCT_NOT_FOUND`. UUID sai → 422. |
| FR-03 | `POST /customers` · `createCustomer` | Body chỉ có `name` và `email`, đều bắt buộc. Trim cả hai rồi chuẩn hóa email về chữ thường khi lưu. Tên dài 1–100 ký tự sau trim, không chứa NUL. Email phải hợp lệ và tối đa 254 ký tự, ở dạng địa chỉ email không kèm tên hiển thị. Dữ liệu hợp lệ và email mới → 201 Customer. Email trùng sau chuẩn hóa → 409 `EMAIL_ALREADY_EXISTS`. Body không hợp lệ → 422. |
| FR-04 | `GET /customers/{customerId}` · `getCustomer` | UUID tồn tại → 200 Customer đúng dữ liệu đã lưu, ví dụ LINH. UUID hợp lệ không tồn tại → 404 `CUSTOMER_NOT_FOUND`. UUID sai → 422. |
| FR-05 | `POST /carts` · `createCart` | Body chỉ có `customerId` bắt buộc. Với khách hàng tồn tại → 201 Cart thuộc khách hàng đó, `OPEN`, `items=[]`, `totalAmount=0`. Tạo thêm cho cùng khách hàng trả một `cartId` khác. UUID khách hàng không tồn tại → 404 `CUSTOMER_NOT_FOUND`. Body không hợp lệ → 422. |
| FR-06 | `GET /carts/{cartId}` · `getCart` | UUID tồn tại → 200 Cart, gồm giỏ rỗng, giỏ có hàng và giỏ `CHECKED_OUT`. Ví dụ SINGLE_GET_CART có 2 BAG và 240.000 VND. UUID hợp lệ không tồn tại → 404 `CART_NOT_FOUND`. UUID sai → 422. |
| FR-07 | `PUT /carts/{cartId}/items/{productId}` · `setCartItem` | Body chỉ có `quantity` bắt buộc, kiểu integer JSON nghiêm ngặt, từ 1 đến 99. Giỏ `OPEN` và sản phẩm tồn tại → 200 Cart đầy đủ, mỗi sản phẩm tối đa một dòng. PUT đặt số lượng tuyệt đối. Gửi lại cùng số lượng giữ nguyên số dòng, số lượng, đơn giá và tổng. Các trường hợp 422, 404 và 409 theo mục 3.1. |
| FR-08 | `POST /orders` · `createOrder` | Body chỉ có `cartId` bắt buộc. Giỏ `OPEN` có hàng → 201 Order `PLACED` với `cancelledAt=null`, cùng `cartId` và `customerId`, snapshot và tổng đúng. Cùng giao dịch đưa cart sang `CHECKED_OUT`. Các trường hợp 422, 404 và 409 theo mục 3.1. |
| FR-09 | `GET /orders/{orderId}` · `getOrder` | UUID tồn tại → 200 Order với trạng thái, tổng và snapshot đã lưu. Ví dụ SINGLE_READ_ORDER có 2 MUG, 160.000 VND và `cancelledAt=null`. UUID hợp lệ không tồn tại → 404 `ORDER_NOT_FOUND`. UUID sai → 422. |
| FR-10 | `POST /orders/{orderId}/cancel` · `cancelOrder` | Gửi UUID của order, không cần body. Order `PLACED` → 200 Order `CANCELLED` với `cancelledAt` UTC. Chỉ trạng thái và thời điểm hủy thay đổi. GET xác nhận order đã lưu và cart vẫn `CHECKED_OUT`. Các trường hợp 422, 404 và 409 theo mục 3.1. |

### 3.1. Bảng quyết định ưu tiên lỗi

Đọc từng nhóm theo thứ tự. Quy tắc đầu tiên khớp quyết định kết quả. Dấu `—` biểu thị điều kiện chưa cần xét. UUID sai bao gồm lỗi định dạng của bất kỳ UUID đầu vào nào của operation.

| Quy tắc | Operation | Input hợp lệ | Tài nguyên chính tồn tại | Trạng thái cho phép | Điều kiện còn lại | Kết quả |
| --- | --- | --- | --- | --- | --- | --- |
| D01 | PUT, checkout, cancel | Không | — | — | — | 422 `VALIDATION_ERROR` |
| D02 | PUT, checkout | Có | Không có cart | — | — | 404 `CART_NOT_FOUND` |
| D03 | PUT, checkout | Có | Có cart | `CHECKED_OUT` | — | 409 `CART_ALREADY_CHECKED_OUT` |
| D04 | PUT | Có | Có cart | `OPEN` | Không có product | 404 `PRODUCT_NOT_FOUND` |
| D05 | PUT | Có | Có cart | `OPEN` | Có product | 200 Cart |
| D06 | Checkout | Có | Có cart | `OPEN` | Không có item | 409 `CART_EMPTY` |
| D07 | Checkout | Có | Có cart | `OPEN` | Có item | 201 Order |
| D08 | Cancel | Có | Không có order | — | — | 404 `ORDER_NOT_FOUND` |
| D09 | Cancel | Có | Có order | `CANCELLED` | — | 409 `ORDER_ALREADY_CANCELLED` |
| D10 | Cancel | Có | Có order | `PLACED` | — | 200 Order |

### 3.2. Chuyển trạng thái

| Đối tượng và trạng thái ban đầu | Sự kiện và điều kiện | Trạng thái sau request |
| --- | --- | --- |
| Cart chưa tồn tại | Tạo cart cho khách hàng tồn tại | Cart `OPEN` và rỗng |
| Cart `OPEN` | PUT hợp lệ | Cart vẫn `OPEN`, số lượng dòng hàng được đặt theo request |
| Cart `OPEN` | Checkout khi giỏ rỗng | Từ chối `CART_EMPTY`, cart vẫn `OPEN` |
| Cart `OPEN` | Checkout khi có hàng | Cart `CHECKED_OUT` và tạo order `PLACED` |
| Cart `CHECKED_OUT` | PUT hoặc checkout lại với input hợp lệ | Từ chối `CART_ALREADY_CHECKED_OUT`, cart và order đã tạo được giữ nguyên |
| Order `PLACED` | Cancel | Order `CANCELLED`, timestamp được ghi một lần, cart vẫn `CHECKED_OUT` |
| Order `CANCELLED` | Cancel lại | Từ chối `ORDER_ALREADY_CANCELLED`, timestamp cũ được giữ nguyên |
| Cart hoặc Order tồn tại | GET | Giữ nguyên trạng thái và dữ liệu |

## 4. Dữ liệu và tính nhất quán

| ID | Yêu cầu | Tiêu chí chấp nhận |
| --- | --- | --- |
| DATA-01 | Máy chủ phải tính toàn bộ số tiền theo VND ở dạng số nguyên, dùng `lineTotal = quantity × unitPrice`, tổng bằng tổng các dòng. Giỏ rỗng có tổng 0. | Dòng 3 NOTE ở 45.000 VND cho 135.000 VND. Thêm 2 MUG ở 80.000 VND đưa tổng giỏ lên 295.000 VND. Gửi dữ liệu tiền như trường dư trong body tạo order trả 422. |
| DATA-02 | Đơn giá CartItem lấy từ catalog lần đầu thêm và giữ nguyên khi PUT lại. Order phải lưu snapshot của các dòng giỏ khi checkout. | Trên DB kiểm thử, đổi giá catalog sau lần thêm đầu rồi PUT lại. Cart vẫn dùng đơn giá cũ. Checkout, đổi tiếp tên/SKU/giá catalog rồi GET đơn. Order giữ tên, SKU, số lượng, đơn giá và tổng tại lần checkout. |
| DATA-03 | PostgreSQL phải thực thi toàn vẹn tham chiếu và các ràng buộc duy nhất, trạng thái, số lượng, tiền và thời điểm hủy. | Migration tạo sáu bảng nghiệp vụ. Thử dữ liệu vi phạm trên DB kiểm thử. Cơ sở dữ liệu từ chối FK không hợp lệ, email đã chuẩn hóa bị trùng, nhiều order cùng cart, nhiều dòng cùng cặp khóa, `quantity` ngoài 1–99, giá không dương, currency ngoài VND hoặc trạng thái không hợp lệ. `cancelledAt` tồn tại đúng khi order `CANCELLED`. |
| TX-01 | Checkout phải ghi order, các dòng snapshot và trạng thái cart trong một giao dịch. | Gây lỗi có kiểm soát sau khi insert order và trước commit trên DB test. Đọc lại bằng session mới. Cart vẫn `OPEN`, các dòng giỏ giữ nguyên, không có order hoặc order item dở dang. |
| TX-02 | Tạo khách hàng đồng thời với cùng email chuẩn hóa phải cho đúng một kết quả thành công. | Hai request độc lập nhận một 201 và một 409 `EMAIL_ALREADY_EXISTS` theo bất kỳ thứ tự nào. Khách hàng thắng có email đã chuẩn hóa và đọc lại được. |
| TX-03 | Checkout đồng thời cùng một cart có hàng phải chỉ sinh một order. | Hai request độc lập nhận một 201 và một 409 `CART_ALREADY_CHECKED_OUT`. Cơ sở dữ liệu có đúng một order theo `cartId`. GET thấy cart `CHECKED_OUT` và order khớp snapshot. |
| TX-04 | Hủy đồng thời cùng một order `PLACED` phải chỉ ghi một lần hủy. | Hai request độc lập nhận một 200 và một 409 `ORDER_ALREADY_CANCELLED`. GET trả đúng snapshot và `cancelledAt` từ response thành công. |
| TX-05 | PUT và checkout cùng cart phải có kết quả tương đương thực hiện tuần tự. Mỗi response đọc phải nhất quán giữa trạng thái, dòng hàng và tổng. | Với cart có hàng, PUT hoàn tất trước → PUT 200 và checkout 201 dùng số lượng mới. Checkout hoàn tất trước → checkout 201 dùng số lượng cũ và PUT 409 `CART_ALREADY_CHECKED_OUT`. GET cart/order sau hai request có cùng các dòng và tổng tại lần checkout. |

## 5. Chuỗi nghiệp vụ cần nghiệm thu

Chạy từ fixture sạch hoặc tạo dữ liệu theo tiền điều kiện. Mỗi chuỗi gồm đúng bốn request. ID đầu ra được dùng ở bước sau như trong bảng.

| ID | Tiền điều kiện | Bốn request theo thứ tự | Kết quả chấp nhận |
| --- | --- | --- | --- |
| SCN-01 | CHAIN_A_CART trống và `OPEN`. | 1. List `sku=MUG-01`. 2. GET product bằng `items[0].productId`. 3. PUT UUID product từ bước 2 vào CHAIN_A_CART với `quantity=2`. 4. GET cart bằng `cartId` từ bước 3. | 200 → 200 → 200 → 200. Giỏ cuối có một dòng MUG, số lượng 2 và 160.000 VND. |
| SCN-02 | Có NOTE và một email hợp lệ chưa dùng. | 1. POST customer. 2. POST cart dùng `customerId` bước 1. 3. PUT NOTE với `quantity=3` vào `cartId` bước 2. 4. POST order dùng `cartId` bước 3. | 201 → 201 → 200 → 201. Order `PLACED` khớp ID khách hàng và giỏ, 3 NOTE và 135.000 VND. |
| SCN-03 | CHAIN_C_CART `OPEN`, có 1 MUG và 2 NOTE. | 1. GET CHAIN_C_CART. 2. POST order dùng `cartId` bước 1. 3. Cancel dùng `orderId` bước 2. 4. GET order dùng `orderId` bước 3. | 200 → 201 → 200 → 200. Order `CANCELLED` có `cancelledAt`, giữ snapshot và tổng 170.000 VND. |

## 6. Yêu cầu vận hành và triển khai

| ID | Yêu cầu | Tiêu chí chấp nhận |
| --- | --- | --- |
| OPS-01 | Compose phải khởi động theo thứ tự PostgreSQL healthy, bootstrap hoàn tất migration và seed nếu bật lab, rồi API sẵn sàng. | Trên volume mới, lệnh trong [README](../README.md) đưa stack lên healthy. Bootstrap thất bại phải có exit code khác 0 và chặn API khởi động. Với volume đã có dữ liệu, chạy lại bootstrap không làm mất dữ liệu đã ghi. |
| OPS-02 | Health endpoint phải tách liveness và readiness. | `GET /health/live` trả 200 `{"status":"ok"}`. `GET /health/ready` trả 200 `{"status":"ready"}` khi API truy vấn được schema DB. Khi DB không truy vấn được, readiness trả 503 `{"status":"unavailable"}` trong khi process API vẫn có thể trả liveness 200. |
| OPS-03 | Bootstrap phải nạp `lab-v1` nguyên tử và có marker phiên bản. Seed lặp cùng phiên bản phải giữ dữ liệu học viên. | DB lab sạch có 4 sản phẩm, 2 khách hàng, 9 giỏ, 10 dòng giỏ, 3 đơn và 4 dòng đơn. ID, FK, snapshot và tổng tiền khớp manifest. Sửa một dòng giỏ và chạy seed lại. Giữ thay đổi, số dòng và một marker. Seed thất bại không để lại dữ liệu dở dang hoặc marker giả. Chế độ chuẩn với `--no-lab` không nạp fixture. |
| OPS-04 | Các lab phải cách ly theo Compose project và volume. Reset chỉ được phép trên đúng lab đã xác nhận, khi API của lab đó ngừng nhận request. | Dữ liệu thay đổi ở A còn sau restart và không xuất hiện ở B. Reset A trả về baseline và giữ nguyên B. Xác nhận khác tên project, sai dấu nhận diện DB hoặc chế độ ngoài lab phải bị từ chối. Reset là thao tác quản trị, không có endpoint nghiệp vụ. |
| OPS-05 | Triển khai phải giới hạn quyền mạng, container và DB. | PostgreSQL không publish host port. API mặc định chỉ publish trên loopback, chạy non-root và chỉ mount secret runtime. Tài khoản runtime không có quyền DDL hoặc ghi catalog. Khi mở lớp qua mạng, cùng chính sách truy cập phải áp dụng cho API, OpenAPI, Swagger và static assets theo [VPS runbook](vps.md). |
| OPS-06 | Kiểm thử tự động phải chạy cách ly với lab và lưu kết quả kèm revision. | `python scripts/test.py` chạy unit, integration PostgreSQL, acceptance HTTP và Chromium. Chạy ghi trên DB hoặc API có marker test phù hợp. Có JUnit, OpenAPI runtime, coverage, log Compose và SHA. Ngưỡng coverage mã ứng dụng của dự án là 80%. |
| OPS-07 | Quy trình sao lưu và khôi phục phải bảo toàn dữ liệu nghiệp vụ và nhận diện riêng của môi trường đích. | Dump DB nguồn, restore sang project riêng ở revision tương ứng, chạy bootstrap và smoke test. So sánh ID, dữ liệu, trạng thái và tổng của các bản ghi đã chọn ở hai môi trường. Nhận diện môi trường ở đích vẫn thuộc project đích. Thực hiện theo [VPS runbook](vps.md). |

## 7. Thiết kế và truy vết kiểm thử

### 7.1. Suy ra điều kiện kiểm thử

| Kỹ thuật CTFL | Điều kiện kiểm thử đề xuất | Yêu cầu liên quan |
| --- | --- | --- |
| Phân vùng tương đương | UUID tồn tại, UUID hợp lệ nhưng vắng mặt, UUID sai cú pháp. SKU bị bỏ qua, SKU hợp lệ khớp, SKU hợp lệ không khớp, SKU sai. Email mới, trùng sau chuẩn hóa, sai định dạng. Quantity số nguyên hợp lệ, ngoài khoảng, số thực, chuỗi, boolean, `null`, thiếu trường. | API-02, FR-01 đến FR-10 |
| Phân tích giá trị biên 3 giá trị | Thử `quantity` với 0, 1, 2, 98, 99, 100. Dùng `name` sau trim dài 0, 1, 2, 99, 100, 101 ký tự và `sku` sau trim và viết hoa dài 0, 1, 2, 39, 40, 41 ký tự. Thử `email` dài 253, 254 và 255 ký tự với phần tên và cấu trúc miền hợp lệ để cô lập giới hạn tổng độ dài. | FR-01, FR-03, FR-07 |
| Bảng quyết định | Một ca cho từng quy tắc D01–D10. Thêm tổ hợp nhiều lỗi, ví dụ cart đã checkout và sản phẩm không tồn tại, hoặc UUID sai và cart không tồn tại. | API-02, FR-07, FR-08, FR-10 |
| Chuyển trạng thái | Kiểm từng dòng ở mục 3.2. Sau thao tác bị từ chối, GET để kiểm trạng thái và dữ liệu đã lưu. | FR-05 đến FR-10 |
| Kiểm thử dựa trên rủi ro | Chạy các tình huống dễ làm sai dữ liệu trước, gồm race, rollback, snapshot giá và reset nhầm lab. Dùng kết nối độc lập cho các cặp request đồng thời và kiểm kết quả đã lưu sau cả hai request. | DATA-01 đến DATA-03, TX-01 đến TX-05, OPS-04 |

Để tạo địa chỉ email mẫu cho FR-03, dùng biểu thức Python `"x" * 64 + "@" + ".".join(("a" * 63, "b" * 63, "c" * n, "example", "com"))`. Với `n` bằng 48, 49 và 50, email dài tương ứng 253, 254 và 255 ký tự. Trên fixture sạch, mã HTTP kỳ vọng lần lượt là 201, 201 và 422.

**Ví dụ test case TC-MAU-01 · Ưu tiên lỗi PUT**

1. **Tiền điều kiện.** Dùng giỏ CHECKED_OUT có alias `SINGLE_READ_ORDER_CART`. Chọn UUID hợp lệ không tồn tại `00000000-0000-4000-8000-000000009999` làm `productId`.
2. **Thao tác.** GET giỏ làm mốc. PUT `/api/v1/carts/{cartId}/items/{productId}` với `{"quantity":1}`.
3. **Kỳ vọng.** HTTP 409, `error.code=CART_ALREADY_CHECKED_OUT`. GET lại giỏ để xác nhận các trường trong representation khớp với mốc trước PUT.
4. **Truy vết.** FR-07, API-03, quy tắc D03.

### 7.2. Ma trận yêu cầu và bằng chứng kiểm thử

Các bí danh dưới đây trỏ tới tệp kiểm thử. Cú pháp `BÍ_DANH::tên_hàm` xác định ca hoặc nhóm ca tham số hóa. **Có ca** biểu thị có bằng chứng cho điều kiện chính của yêu cầu. **Một phần** chỉ rõ phần đã kiểm và phần còn cần bổ sung. **Thủ công** dùng quy trình vận hành làm bằng chứng khi thực thi.

| Bí danh | Tệp |
| --- | --- |
| CATALOG | [Test catalog và customers](../tests/acceptance/test_catalog_customers.py) |
| FLOW | [Test carts và orders](../tests/acceptance/test_carts_orders.py) |
| RACE | [Test cạnh tranh qua HTTP](../tests/acceptance/test_concurrency.py) |
| CHAIN | [Test ba chuỗi](../tests/acceptance/test_chains.py) |
| DOC | [Smoke test OpenAPI và Swagger](../tests/acceptance/test_docs.py) |
| CONTRACT | [Unit test hợp đồng OpenAPI](../tests/unit/test_contract.py) |
| INPUT | [Unit test validation](../tests/unit/test_validation.py) |
| HTTP | [Unit test biên HTTP](../tests/unit/test_http_boundary.py) |
| DB | [Integration test schema và seed](../tests/integration/test_seed_and_schema.py) |
| TRANS | [Integration test giao dịch](../tests/integration/test_transactions.py) |
| RUN | [Bộ chạy Docker và lifecycle](../scripts/test.py) |

| Yêu cầu | Ưu tiên kiểm thử | Bằng chứng liên kết | Mức và điều kiện còn lại |
| --- | --- | --- | --- |
| API-01 | Cao | `CONTRACT::test_openapi_documents_public_contract_and_fixture_examples`, `CATALOG::test_create_customer_normalizes_and_reads_back`, `FLOW::test_create_cart_and_read_it_back`, `FLOW::test_checkout_creates_snapshot_and_closes_cart` | Có ca |
| API-02 | Cao | `CATALOG::test_bad_customer_payload`, `CATALOG::test_malformed_json_returns_envelope_without_input`, `HTTP::test_rejects_invalid_json_encoding_as_validation_error`, `FLOW::test_put_checks_validation_cart_status_then_product` | Một phần. Bổ sung GET đối chiếu trước/sau mỗi ca lỗi thao tác ghi. |
| API-03 | Cao | `HTTP::test_unexpected_error_returns_request_id_without_logging_inputs`, `FLOW::test_put_checks_validation_cart_status_then_product`, `RUN::lifecycle` | Một phần. Bổ sung kiểm log với body và `Authorization` chứa giá trị đánh dấu giả. |
| API-04 | Cao | `CONTRACT::test_openapi_is_valid_and_has_exact_operations`, `CONTRACT::test_openapi_documents_public_contract_and_fixture_examples`, `DOC::test_operational_health_and_swagger`, `DOC::test_swagger_try_it_out` | Có ca |
| FR-01 | Trung bình | `CATALOG::test_catalog_returns_sorted_fixture_and_filter`, `CATALOG::test_invalid_sku`, `HTTP::test_rejects_normalized_sku_that_cannot_be_queried` | Một phần. Bổ sung các độ dài hợp lệ 1, 2, 39, 40. |
| FR-02 | Trung bình | `CATALOG::test_read_product_and_missing_ids` | Có ca |
| FR-03 | Cao | `CATALOG::test_create_customer_normalizes_and_reads_back`, `CATALOG::test_bad_customer_payload`, `CATALOG::test_seed_customer_and_duplicate_email`, `HTTP::test_rejects_null_character_in_customer_name` | Một phần. Bổ sung biên tên hợp lệ, biên email 253–255 có cấu trúc hợp lệ và email kèm tên hiển thị. |
| FR-04 | Trung bình | `CATALOG::test_seed_customer_and_duplicate_email` | Có ca |
| FR-05 | Cao | `FLOW::test_create_cart_and_read_it_back` | Có ca |
| FR-06 | Trung bình | `FLOW::test_create_cart_and_read_it_back`, `FLOW::test_read_seeded_populated_and_checked_out_carts` | Có ca |
| FR-07 | Cao | `FLOW::test_put_add_update_repeat_and_read`, `FLOW::test_put_rejects_invalid_quantity`, `FLOW::test_put_checks_validation_cart_status_then_product`, `INPUT::test_accepts_strict_quantity_bounds` | Một phần. Bổ sung HTTP đặt số lượng 98 và 99 rồi đọc lại tổng đã lưu. Kiểm riêng body thiếu `quantity` và body có trường dư. |
| FR-08 | Cao | `FLOW::test_checkout_creates_snapshot_and_closes_cart`, `FLOW::test_checkout_conflicts_and_missing_ids` | Một phần. Bổ sung ca HTTP gửi body thiếu `cartId`. |
| FR-09 | Trung bình | `FLOW::test_read_seeded_order_and_missing_ids`, `FLOW::test_cancel_persists_time_keeps_snapshot_and_cart_closed` | Có ca |
| FR-10 | Cao | `FLOW::test_cancel_persists_time_keeps_snapshot_and_cart_closed`, `FLOW::test_cancel_rejects_missing_and_cancelled_orders` | Có ca |
| DATA-01 | Cao | `FLOW::test_put_add_update_repeat_and_read`, `FLOW::test_checkout_creates_snapshot_and_closes_cart`, `FLOW::test_checkout_conflicts_and_missing_ids` | Có ca |
| DATA-02 | Cao | `TRANS::test_cart_price_and_order_snapshot_survive_catalog_changes` | Có ca |
| DATA-03 | Cao | `DB::test_migrated_schema_enforces_integrity`, `TRANS::test_duplicate_customer_conflict_rolls_back_session`, `TRANS::test_parallel_checkout_uses_separate_sessions_and_persists_one_order` | Một phần. Bổ sung negative test độc lập cho từng FK, khóa ghép và ràng buộc duy nhất chưa được kiểm trực tiếp ở DB. |
| TX-01 | Cao | `TRANS::test_checkout_rollback_after_order_insert` | Một phần. Ca đã kiểm giỏ còn OPEN và không có order/order item. Bổ sung đối chiếu từng dòng giỏ trước/sau rollback. |
| TX-02 | Cao | `RACE::test_duplicate_email_creates_exactly_one_customer` | Có ca |
| TX-03 | Cao | `RACE::test_parallel_checkouts_only_place_one_order`, `TRANS::test_parallel_checkout_uses_separate_sessions_and_persists_one_order` | Có ca |
| TX-04 | Cao | `RACE::test_parallel_cancel_sets_one_timestamp` | Có ca |
| TX-05 | Cao | `RACE::test_put_racing_checkout_persists_consistent_snapshot` | Một phần. Ca kiểm kết quả của thứ tự thực tế từng lần chạy. Bổ sung ca điều phối để ép cả hai thứ tự và ca GET trong khi đang ghi. |
| SCN-01 | Cao | `CHAIN::test_chain_a_find_and_add_to_cart` | Có ca |
| SCN-02 | Cao | `CHAIN::test_chain_b_order_for_new_customer` | Có ca |
| SCN-03 | Cao | `CHAIN::test_chain_c_cancel_and_read_back` | Có ca |
| OPS-01 | Cao | `RUN::lifecycle` | Một phần. Bổ sung ca ép bootstrap thất bại trên stack riêng và xác nhận API chưa chạy. |
| OPS-02 | Cao | `DOC::test_operational_health_and_swagger`, `HTTP::test_readiness_fails_when_postgres_is_unavailable` | Một phần. Ca readiness 503 dùng DB giả lập. Bổ sung ca mất kết nối và khôi phục PostgreSQL trên Compose test. |
| OPS-03 | Cao | `DB::test_seed_is_idempotent_and_reset_restores_baseline`, `RUN::lifecycle` | Một phần. Bổ sung ca seed lỗi giữa chừng và ca Compose `--no-lab`. |
| OPS-04 | Cao | `RUN::lifecycle`, `DB::test_seed_is_idempotent_and_reset_restores_baseline` | Một phần. Bổ sung ca từ chối reset khi lệch xác nhận, lệch marker và khi tắt lab. |
| OPS-05 | Cao | [Cấu hình Compose](../compose.yaml), [Dockerfile](../Dockerfile), [VPS runbook](vps.md) | Thủ công. Kiểm port, UID, mount, quyền DB và chính sách truy cập trên môi trường triển khai. |
| OPS-06 | Cao | `RUN::run_suites`, [CI workflow](../.github/workflows/ci.yaml) | Có ca |
| OPS-07 | Cao | [Kịch bản backup và restore](vps.md#backup-and-restore-rehearsal) | Thủ công. Lưu kết quả so sánh dữ liệu và project đích của lần diễn tập. |

### 7.3. Điều kiện bắt đầu, kết thúc và ghi nhận kết quả

- **Bắt đầu.** Ghi commit và fixture version. Xác minh readiness, export OpenAPI và kiểm marker trước khi chạy ca ghi vào môi trường test. Dùng email giả riêng cho từng lượt. Dùng cart/order riêng cho ca ghi hoặc reset lab thử. Có thể dùng `not-a-uuid` và UUID vắng mặt trong TC-MAU-01 cho các phân vùng tương ứng.
- **Kết thúc.** Chạy các điều kiện đã chọn, đối chiếu kết quả thực tế với tiêu chí chấp nhận và liên kết lỗi về yêu cầu. Bộ kiểm thử bắt buộc của dự án phải chạy qua, không skip, đạt ngưỡng coverage mã ứng dụng và lưu báo cáo. Ghi riêng điều kiện chưa kiểm, ngoại lệ được chấp nhận và lý do.
- **Bằng chứng.** Với mỗi ca, lưu ID ca, ID yêu cầu, revision, tiền điều kiện, dữ liệu, request, HTTP status, điểm đối chiếu response, kết quả thực tế và ID lỗi nếu có. Với CI, tham chiếu JUnit, OpenAPI, coverage và log trong `artifacts/minishop-test/<run-id>/`. Tỷ lệ yêu cầu hoặc điều kiện đã kiểm được tính từ ma trận và kết quả ca. Tỷ lệ coverage mã nguồn được lấy từ báo cáo coverage.

Lần chạy Docker dùng để đối chiếu baseline `73ab7c5` có báo cáo `78f72509e164`. Kết quả gồm 28 unit, 6 integration, 40 acceptance, không skip, 93% coverage câu lệnh ứng dụng và ca Compose lifecycle đạt. Khi dùng ma trận cho revision mới, ghi lại kết quả của lần chạy tương ứng.
