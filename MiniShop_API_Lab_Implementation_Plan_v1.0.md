# Mini Shop API Lab · Implementation Plan v1.0

**Mục tiêu.** Xây Mini Shop thành repo độc lập để Codex implement trước. Sản phẩm là backend phục vụ lớp API testing, có PostgreSQL, OpenAPI và Swagger UI. Từ VPS đã có Docker Engine và Compose v2, một lệnh Docker Compose sẽ build app, khởi động DB, chạy migration/seed, rồi đưa API lên trạng thái sẵn sàng.

**Đầu ra.** Một repo chạy được, 10 API operation nghiệp vụ, 3 chain × 4 request, dữ liệu mẫu/reset, test unit và test qua HTTP trên PostgreSQL thật, CI, Dockerfile, Compose và hướng dẫn VPS. API lab này có thể dùng lại về sau làm sản phẩm mẫu hoặc bộ tham chiếu cho Agent Harness.

## 1. Quyết định kỹ thuật

| Mục | Quyết định |
|---|---|
| Runtime | Python 3.12, FastAPI, Pydantic v2 với email-validator, Uvicorn, một process API cho pilot. |
| Storage | PostgreSQL 17, SQLAlchemy 2.x đồng bộ và psycopg 3. Alembic quản lý schema. Mỗi request dùng một session, service ghi có transaction rõ ràng. |
| Contract | API JSON tại /api/v1. /openapi.json và /docs dùng cùng origin. Schema runtime là bản OpenAPI chính, CI lưu bản xuất để review thay đổi. Swagger UI dùng static assets đã pin và phục vụ từ image. |
| Triển khai | Một image runtime dùng cho bootstrap và API. Compose quản lý PostgreSQL, bootstrap và API. Test runner dùng build target riêng có dependencies kiểm thử. App và bootstrap tham chiếu cùng image đã build. |
| Dữ liệu | Một Compose project và PostgreSQL volume cho mỗi lớp hoặc nhóm. Khi cần từng học viên độc lập, dùng project và cổng riêng cho từng người. |
| Domain | Catalog, customer, cart, order. Một currency VND, số tiền nguyên theo đồng. Đơn có PLACED hoặc CANCELLED. Thanh toán, tồn kho, vận chuyển và user account nằm ngoài phiên bản này. |

Không có phụ thuộc runtime vào OpenAI hay Agent Harness. Pin dependency trong lockfile và pin Python/PostgreSQL image theo phiên bản đã test. Dùng một schema nghiệp vụ và kết thúc transaction tại từng request ghi. Tôi chọn quantity 1–99, checkout lặp trả 409 và hủy lặp trả 409 để giữ bài tập về xung đột trạng thái. Inventory để sau để giữ đúng bốn thực thể đã chốt.

## 2. HTTP và OpenAPI contract

### Quy ước chung

- JSON dùng camelCase. ID theo UUID, sinh mới phía server. Dữ liệu mẫu dùng UUID cố định. Thời gian ISO 8601 UTC. Contract ghi rõ nullable, required và giới hạn.
- Request sai định dạng hoặc vi phạm validation trả 422. ID đúng UUID nhưng không tồn tại trả 404. Xung đột trạng thái hoặc email trùng trả 409. GET danh sách không có kết quả trả 200 với mảng rỗng.
- Lỗi thống nhất theo dạng { "error": { "code": "CART_EMPTY", "message": "...", "details": [] } }. Map validation error về cùng envelope, gồm vị trí trường ở details khi áp dụng. Lỗi 500 trả message chung và request ID, không lộ SQL, credential hoặc stack trace.
- Body tạo/cập nhật khai báo trường tường minh và từ chối trường dư. Trim name/email, chuẩn hóa email về chữ thường trước khi lưu. Name 1–100 ký tự sau trim. Email tối đa 254 ký tự và đúng định dạng. Quantity là số nguyên JSON nghiêm ngặt, 1–99.
- Amount trả về là integer theo VND. Tính phía server. Response sau khi ghi trả trạng thái mới. POST tạo tài nguyên trả 201 và Location cùng origin (path tương đối chấp nhận được). PUT và cancel trả 200 với representation để chain đọc ID.
- Dùng operationId ổn định như bảng dưới, tags Products / Customers / Carts / Orders và examples có ID từ fixture. /health/live và /health/ready là endpoint vận hành ngoài 10 operation, ẩn khỏi OpenAPI giảng dạy. /health/ready kiểm DB và trả 503 khi chưa sẵn sàng.

### 10 operation nghiệp vụ

| # | Method và path dưới /api/v1 | operationId | Input → Output | Ca lỗi quan trọng |
|---|---|---|---|---|
| 1 | GET /products | listProducts | Query sku tùy chọn, so khớp chính xác sau trim/uppercase. 200 {items, total}. items sắp theo sku. | 422 nếu sku có mặt nhưng rỗng/sai giới hạn. SKU không có trả items rỗng. |
| 2 | GET /products/{productId} | getProduct | UUID → 200 Product. | 404 PRODUCT_NOT_FOUND, 422 UUID sai. |
| 3 | POST /customers | createCustomer | {name,email} → 201 Customer. | 422 thiếu/sai field, 409 EMAIL_ALREADY_EXISTS, gồm email chỉ khác chữ hoa/thường. |
| 4 | GET /customers/{customerId} | getCustomer | UUID → 200 Customer. | 404 CUSTOMER_NOT_FOUND, 422 UUID sai. |
| 5 | POST /carts | createCart | {customerId} → 201 Cart OPEN, items rỗng, totalAmount 0. Một customer có thể có nhiều cart. | 404 CUSTOMER_NOT_FOUND, 422 payload sai. |
| 6 | GET /carts/{cartId} | getCart | UUID → 200 Cart, đọc được cả OPEN và CHECKED_OUT. | 404 CART_NOT_FOUND, 422 UUID sai. |
| 7 | PUT /carts/{cartId}/items/{productId} | setCartItem | {quantity} → 200 Cart đầy đủ. Gửi lại cùng quantity giữ nguyên giá trị và tổng, không tăng số dòng. | 404 CART_NOT_FOUND hoặc PRODUCT_NOT_FOUND, 409 CART_ALREADY_CHECKED_OUT, 422 quantity sai. |
| 8 | POST /orders | createOrder | {cartId} → 201 Order PLACED. Copy dòng hàng và giá sang order, đồng thời đóng cart. | 404 CART_NOT_FOUND, 409 CART_EMPTY hoặc CART_ALREADY_CHECKED_OUT. |
| 9 | GET /orders/{orderId} | getOrder | UUID → 200 Order có snapshot items, status và totalAmount. | 404 ORDER_NOT_FOUND, 422 UUID sai. |
| 10 | POST /orders/{orderId}/cancel | cancelOrder | UUID, không cần body → 200 Order CANCELLED với cancelledAt. | 404 ORDER_NOT_FOUND, 409 ORDER_ALREADY_CANCELLED. |

| Schema | Trường public |
|---|---|
| Product | productId, sku, name, unitPrice, currency. |
| Customer | customerId, name, email, createdAt. |
| Cart | cartId, customerId, status, items, totalAmount, currency, createdAt. |
| CartItem | productId, sku, name, quantity, unitPrice, lineTotal. |
| Order | orderId, cartId, customerId, status, items, totalAmount, currency, createdAt, cancelledAt. |
| OrderItem | productId, sku, name, quantity, unitPrice, lineTotal. sku, name và giá là snapshot. |

Áp dụng giới hạn sku 1–40 ký tự. Catalog cố định trong scope này. Cart item đặt giá theo lần đầu thêm từ catalog và giữ giá khi PUT lại. Order snapshot lưu sku, name và giá tại checkout. Mỗi lineTotal = quantity × unitPrice. Tổng order là tổng snapshot, giữ nguyên sau cancel. Cart đã checkout giữ nguyên trạng thái, kể cả khi order bị hủy.

**Thứ tự lỗi khi có nhiều điều kiện cùng sai.** Validate schema/UUID trước. Với PUT, kiểm cart tồn tại → cart còn OPEN → product tồn tại. Với checkout, kiểm cart tồn tại → OPEN → có item. Cancel kiểm order tồn tại → còn PLACED. Đưa cùng thứ tự vào test để hành vi dễ dạy.

## 3. PostgreSQL, migration và giao dịch

| Table | Thiết kế tối thiểu |
|---|---|
| products | UUID PK, sku UNIQUE, name, unit_price BIGINT có CHECK dương, currency CHECK VND. |
| customers | UUID PK, email đã normalize UNIQUE, name, created_at TIMESTAMPTZ. |
| carts | UUID PK, customer_id FK, status CHECK OPEN/CHECKED_OUT, created_at. Thêm index customer_id. |
| cart_items | PK (cart_id, product_id), FK cart và product, quantity CHECK 1–99, unit_price BIGINT. |
| orders | UUID PK, cart_id UNIQUE và FK, customer_id FK, status CHECK PLACED/CANCELLED, total_amount BIGINT, currency, created_at, cancelled_at. CHECK trạng thái hủy khớp cancelled_at. |
| order_items | PK (order_id, product_id), FK order và product, sku/name/giá snapshot, quantity, unit_price. |

Dùng TIMESTAMPTZ và UTC, tên rõ cho constraint để map IntegrityError. Order không tự mở lại cart. FK giữ dữ liệu tham chiếu để có thể kiểm chứng trạng thái qua API sau cancel. DB migration phải hỗ trợ nâng schema trên volume đã có dữ liệu.

### Luồng ghi và concurrency

1. **Tạo customer.** Chuẩn hóa email trước insert. UNIQUE là lớp kiểm cuối cho hai request đồng thời. Sau lỗi vi phạm constraint, rollback rồi map đúng constraint sang 409.
2. **PUT cart item.** Bắt đầu transaction, khóa row cart bằng SELECT FOR UPDATE, kiểm trạng thái, kiểm product, upsert theo khóa (cart_id, product_id) với quantity tuyệt đối. Trả Cart từ snapshot nhất quán. Lặp cùng request không tăng số dòng hay số lượng.
3. **Checkout.** Khóa cùng row cart và theo cùng thứ tự như PUT. Kiểm giỏ đủ điều kiện, đọc item, insert order + snapshots, update cart CHECKED_OUT trong một transaction. UNIQUE(cart_id) là lớp bảo vệ thứ hai. Nếu lỗi giữa chừng, toàn bộ transaction rollback. Hai checkout song song cùng cart cho một 201 và một 409.
4. **Cancel.** Khóa order row hoặc dùng UPDATE có điều kiện status=PLACED kèm RETURNING. Ghi cancelledAt UTC đúng một lần. Hai cancel song song cho một 200 và một 409. Snapshot và cart không đổi.
5. **Đọc cart/order.** Dùng truy vấn hoặc snapshot nhất quán để header, items và total của cùng response không bị lệch khi có ghi đồng thời. GET không đổi trạng thái.

## 4. Dữ liệu seed PostgreSQL và bài thực hành

### 4.1 Manifest chuẩn · lab-v1

Codex tạo `app/fixtures/lab-v1.json` từ manifest dưới đây và dùng chung cho seed PostgreSQL, ví dụ Swagger và bộ kiểm thử. Toàn bộ dữ liệu khách hàng là giả. Bộ seed gồm **4 sản phẩm, 2 khách hàng, 9 giỏ, 10 dòng giỏ, 3 đơn và 4 dòng đơn**.

`key` là alias để tham chiếu trong fixture. Seed phải resolve alias ra UUID và lưu đúng FK. Ví dụ `cartItems[].cart` trỏ tới `carts[].key`. Dùng `id` làm khóa chính của row. Các UUID bên dưới là giá trị thực để điền vào Swagger.

~~~json
{
  "version": "lab-v1",
  "products": [
    {"key": "MUG", "id": "00000000-0000-4000-8000-000000000101", "sku": "MUG-01", "name": "Mini Shop Mug", "unitPrice": 80000, "currency": "VND"},
    {"key": "NOTE", "id": "00000000-0000-4000-8000-000000000102", "sku": "NOTE-01", "name": "Mini Shop Notebook", "unitPrice": 45000, "currency": "VND"},
    {"key": "PEN", "id": "00000000-0000-4000-8000-000000000103", "sku": "PEN-01", "name": "Mini Shop Pen", "unitPrice": 25000, "currency": "VND"},
    {"key": "BAG", "id": "00000000-0000-4000-8000-000000000104", "sku": "BAG-01", "name": "Mini Shop Tote Bag", "unitPrice": 120000, "currency": "VND"}
  ],
  "customers": [
    {"key": "LINH", "id": "00000000-0000-4000-8000-000000000201", "name": "Linh Nguyen", "email": "linh.seed@example.com", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "AN", "id": "00000000-0000-4000-8000-000000000202", "name": "An Tran", "email": "an.seed@example.com", "createdAt": "2026-01-01T00:00:00Z"}
  ],
  "carts": [
    {"key": "CHAIN_A_CART", "id": "00000000-0000-4000-8000-000000000301", "customer": "LINH", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "CHAIN_C_CART", "id": "00000000-0000-4000-8000-000000000302", "customer": "AN", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "SINGLE_GET_CART", "id": "00000000-0000-4000-8000-000000000303", "customer": "LINH", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "SINGLE_PUT_CART", "id": "00000000-0000-4000-8000-000000000304", "customer": "LINH", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "SINGLE_CHECKOUT_CART", "id": "00000000-0000-4000-8000-000000000305", "customer": "AN", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "SINGLE_READ_ORDER_CART", "id": "00000000-0000-4000-8000-000000000306", "customer": "LINH", "status": "CHECKED_OUT", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "SINGLE_CANCEL_CART", "id": "00000000-0000-4000-8000-000000000307", "customer": "AN", "status": "CHECKED_OUT", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "EMPTY_CART", "id": "00000000-0000-4000-8000-000000000308", "customer": "AN", "status": "OPEN", "createdAt": "2026-01-01T00:00:00Z"},
    {"key": "ALREADY_CANCELLED_CART", "id": "00000000-0000-4000-8000-000000000309", "customer": "LINH", "status": "CHECKED_OUT", "createdAt": "2026-01-01T00:00:00Z"}
  ],
  "cartItems": [
    {"cart": "CHAIN_C_CART", "product": "MUG", "quantity": 1, "unitPrice": 80000},
    {"cart": "CHAIN_C_CART", "product": "NOTE", "quantity": 2, "unitPrice": 45000},
    {"cart": "SINGLE_GET_CART", "product": "BAG", "quantity": 2, "unitPrice": 120000},
    {"cart": "SINGLE_PUT_CART", "product": "NOTE", "quantity": 1, "unitPrice": 45000},
    {"cart": "SINGLE_CHECKOUT_CART", "product": "MUG", "quantity": 1, "unitPrice": 80000},
    {"cart": "SINGLE_CHECKOUT_CART", "product": "PEN", "quantity": 2, "unitPrice": 25000},
    {"cart": "SINGLE_READ_ORDER_CART", "product": "MUG", "quantity": 2, "unitPrice": 80000},
    {"cart": "SINGLE_CANCEL_CART", "product": "NOTE", "quantity": 2, "unitPrice": 45000},
    {"cart": "SINGLE_CANCEL_CART", "product": "PEN", "quantity": 1, "unitPrice": 25000},
    {"cart": "ALREADY_CANCELLED_CART", "product": "BAG", "quantity": 1, "unitPrice": 120000}
  ],
  "orders": [
    {"key": "SINGLE_READ_ORDER", "id": "00000000-0000-4000-8000-000000000401", "cart": "SINGLE_READ_ORDER_CART", "customer": "LINH", "status": "PLACED", "totalAmount": 160000, "currency": "VND", "createdAt": "2026-01-01T00:10:00Z", "cancelledAt": null},
    {"key": "SINGLE_CANCEL_ORDER", "id": "00000000-0000-4000-8000-000000000402", "cart": "SINGLE_CANCEL_CART", "customer": "AN", "status": "PLACED", "totalAmount": 115000, "currency": "VND", "createdAt": "2026-01-01T00:10:00Z", "cancelledAt": null},
    {"key": "ALREADY_CANCELLED_ORDER", "id": "00000000-0000-4000-8000-000000000403", "cart": "ALREADY_CANCELLED_CART", "customer": "LINH", "status": "CANCELLED", "totalAmount": 120000, "currency": "VND", "createdAt": "2026-01-01T00:10:00Z", "cancelledAt": "2026-01-01T00:15:00Z"}
  ],
  "orderItems": [
    {"order": "SINGLE_READ_ORDER", "product": "MUG", "sku": "MUG-01", "name": "Mini Shop Mug", "quantity": 2, "unitPrice": 80000},
    {"order": "SINGLE_CANCEL_ORDER", "product": "NOTE", "sku": "NOTE-01", "name": "Mini Shop Notebook", "quantity": 2, "unitPrice": 45000},
    {"order": "SINGLE_CANCEL_ORDER", "product": "PEN", "sku": "PEN-01", "name": "Mini Shop Pen", "quantity": 1, "unitPrice": 25000},
    {"order": "ALREADY_CANCELLED_ORDER", "product": "BAG", "sku": "BAG-01", "name": "Mini Shop Tote Bag", "quantity": 1, "unitPrice": 120000}
  ]
}
~~~

Bảng ánh xạ vào PostgreSQL lần lượt là `products`, `customers`, `carts`, `cart_items`, `orders`, `order_items`. Schema vẫn dùng tên cột snake_case theo phần 3. Tính `lineTotal = quantity × unitPrice` khi trả response. Với order, kiểm `totalAmount` bằng tổng snapshot item trước khi insert. Dùng dữ liệu của order item cho lịch sử đơn.

### 4.2 Bản đồ dữ liệu cho 10 bài single API

Tất cả path bên dưới dùng prefix `/api/v1`. URL path và request body nhận UUID đã resolve, không nhận alias. Các bài chạy từ bộ seed ban đầu, với dữ liệu riêng cho từng thao tác ghi. Ca tạo customer dùng địa chỉ duy nhất theo lượt chạy trong automation.

| # | Dữ liệu nhập | Kết quả cần kiểm tra |
|---|---|---|
| 1 | `GET /products?sku=MUG-01` | `200`, một sản phẩm MUG, giá 80.000 đ. Bỏ query thì trả 4 SKU theo thứ tự BAG-01, MUG-01, NOTE-01, PEN-01. |
| 2 | `GET /products/{productId}` dùng **NOTE** | `200`, SKU NOTE-01, giá 45.000 đ. |
| 3 | `POST /customers` với `{"name":"Minh Le","email":"minh.single@example.com"}` | `201`, có customerId mới và Location. Ôn case email trùng bằng `LINH.SEED@example.com` để nhận `409 EMAIL_ALREADY_EXISTS`. |
| 4 | `GET /customers/{customerId}` dùng **LINH** | `200`, Linh Nguyen và `linh.seed@example.com`. |
| 5 | `POST /carts` với customerId của **AN** | `201`, giỏ mới `OPEN`, items rỗng, tổng 0. |
| 6 | `GET /carts/{cartId}` dùng **SINGLE_GET_CART** | `200`, 2 BAG, tổng 240.000 đ. |
| 7 | `PUT /carts/{cartId}/items/{productId}` dùng **SINGLE_PUT_CART**, **NOTE**, quantity 3 | `200`, quantity từ 1 thành 3, tổng 135.000 đ. Gửi lại cùng payload vẫn có đúng 1 dòng, số lượng 3. |
| 8 | `POST /orders` với cartId của **SINGLE_CHECKOUT_CART** | `201`, đơn `PLACED`, 1 MUG + 2 PEN, tổng 130.000 đ. Giỏ **EMPTY_CART** trả `409 CART_EMPTY`. |
| 9 | `GET /orders/{orderId}` dùng **SINGLE_READ_ORDER** | `200`, `PLACED`, 2 MUG, tổng 160.000 đ, cancelledAt là null. |
| 10 | `POST /orders/{orderId}/cancel` dùng **SINGLE_CANCEL_ORDER** | `200`, `CANCELLED`, có cancelledAt, tổng vẫn 115.000 đ. Đơn **ALREADY_CANCELLED_ORDER** cho ca lỗi `409 ORDER_ALREADY_CANCELLED`. |

Dùng UUID `00000000-0000-4000-8000-000000009999` cho bài kiểm tra tài nguyên không tồn tại. Với UUID sai định dạng như `not-a-uuid`, kiểm `422`. Các hàng ghi trên bảng có thể làm thay đổi fixture của chính bài đó. Khi học viên muốn chạy lại case thành công sau checkout hoặc cancel, cấp môi trường mới hoặc reset stack lab của họ.

### 4.3 Dữ liệu và assertion của ba chain

| Chain | Bốn request theo thứ tự | Dữ liệu truyền và kiểm tra |
|---|---|---|
| **A · Tìm và thêm vào giỏ** | listProducts → getProduct → setCartItem → getCart | Tìm SKU **MUG-01**. Dùng items[0].productId để đọc chi tiết, lấy productId từ chi tiết đưa vào PUT cho **CHAIN_A_CART** với quantity 2. Dùng cartId do PUT trả về để đọc giỏ. Kiểm đúng MUG, qty 2, tổng 160.000 đ. |
| **B · Tạo đơn cho customer mới** | createCustomer → createCart → setCartItem → createOrder | Tạo email riêng như `minh.chainb@example.com`, dùng customerId tạo giỏ, cartId đưa vào PUT **NOTE** với quantity 3. Dùng cartId từ PUT để checkout. Kiểm `PLACED`, đúng customerId, đúng cartId và tổng 135.000 đ. |
| **C · Hủy đơn và đọc lại** | getCart → createOrder → cancelOrder → getOrder | Đọc **CHAIN_C_CART** có 1 MUG + 2 NOTE. Dùng cartId từ output GET để checkout, orderId từ checkout để hủy, orderId từ cancel để GET. Kiểm `CANCELLED`, cancelledAt và snapshot giữ tổng 170.000 đ. |

Swagger và README cần nêu rõ field copy ở từng bước và kết quả mong đợi. Automation xác nhận ID từ response của bước trước xuất hiện trong request bước sau. Fixture của mỗi chain được cô lập với bài single ghi dữ liệu.

### 4.4 Tích hợp seed, reset và kiểm thử

1. **Sau migration.** Container `bootstrap` chỉ seed khi lab mode bật. Trong một transaction, khóa thao tác seed theo database, kiểm `fixture_seed_history`, kiểm alias/FK/tổng tiền, insert theo thứ tự sản phẩm → khách hàng → giỏ → dòng giỏ → đơn → dòng đơn, rồi ghi marker `lab-v1`. Khi có lỗi, rollback cả dữ liệu và marker. API chỉ khởi động sau khi bootstrap hoàn thành.
2. **Seed lặp và nâng phiên bản.** Marker và seed nằm cùng transaction. Chạy lại cùng version trả trạng thái đã áp dụng và giữ dữ liệu học viên. Phiên bản mới bổ sung có chủ đích theo bước seed riêng. Giữ ổn định các ID đã được tài liệu hoặc test tham chiếu. Đối với dữ liệu seed có sẵn nhưng thiếu marker hoặc trùng ID/SKU ngoài dự kiến, báo lỗi rõ để vận hành đối soát.
3. **Reset có xác nhận.** Lệnh quản trị kiểm lab mode và danh tính Compose project/database. Operator dừng API nhận request, xác nhận đúng project, rồi chạy reset bằng credential quản trị riêng. Reset bỏ dữ liệu nghiệp vụ của đúng DB lab, xóa marker tương ứng và áp lại manifest trong transaction. Không expose reset qua HTTP. Restart Docker thông thường giữ dữ liệu.
4. **Nghiệm thu seed.** DB trống có đúng số dòng của manifest. Kiểm FK, các giỏ rỗng, snapshot đơn và tổng tiền qua HTTP. Thay đổi một fixture bằng API rồi chạy seed lại hoặc restart để xác minh dữ liệu thay đổi còn nguyên. Reset trả lại baseline. Đổi dữ liệu ở project A và xác minh project B giữ nguyên.
5. **Test độc lập.** Acceptance suite chạy trên PostgreSQL và Compose project riêng. Fixture dùng cho checkout/cancel có bản riêng cho happy path, retry và concurrency. Các test không dựa vào thứ tự chạy. OpenAPI, README và test lấy ví dụ từ cùng manifest để giảm lệch dữ liệu.

## 5. Bố cục repo và thứ tự triển khai

~~~text
minishop-api-lab/
  app/
    main.py
    config.py
    db.py
    errors.py
    routers/           products, customers, carts, orders, health
    schemas/           Pydantic request và response
    models/            SQLAlchemy models
    services/          cart, checkout, cancel và domain rules
    fixtures/          lab-v1.json, seed và lab reset
    static/swagger/    Swagger assets đã pin
  migrations/          Alembic config và revisions
  tests/
    unit/
    integration/
    acceptance/        HTTP, OpenAPI, chains và concurrency
  docs/                VPS runbook và bài thực hành
  Dockerfile
  compose.yaml
  compose.test.yaml
  .env.example
  .dockerignore
  .gitignore
  README.md
~~~

| Bước | Việc của Codex | Điều kiện xong |
|---|---|---|
| **1 · Skeleton** | Tạo FastAPI app, cấu hình, Dockerfile, Compose, DB health, Alembic và fixture manifest. | Từ volume mới, một lệnh đưa API và PostgreSQL lên. /docs và /openapi.json tải. |
| **2 · Catalog và Customer** | Model, migration, API 1–4, lỗi và unit/integration tests. | Filter, 404, validation và email UNIQUE chạy qua HTTP trên PostgreSQL. |
| **3 · Cart** | API 5–7, transaction, upsert và validation. | PUT lặp giữ nguyên quantity và tổng tiền. Fixtures cho bài đơn hoạt động. |
| **4 · Order** | API 8–10, snapshot, khóa hàng, cancel và tests đồng thời. | Checkout/cancel đúng trạng thái. Hai request đồng thời chỉ có một kết quả thành công. |
| **5 · Dạy và nghiệm thu** | Swagger examples, ba bài chain, acceptance suite, CI, hướng dẫn VPS. | Tất cả 10 API, ba chain và smoke VPS đạt từ checkout sạch. |

Chốt bảng HTTP contract và schema examples trước code nghiệp vụ. FastAPI sinh OpenAPI từ schema đã khai báo, test contract xác nhận khớp bảng trên. Giữ router mỏng, business rule và transaction thuộc service. Mỗi chặng chạy test tương ứng trước khi chuyển bước. Khi làm CI, log version app/DB và lưu JUnit cùng bản OpenAPI. Dùng user fixture giả trong test report.

## 6. Docker và VPS

### Container startup

| Container | Yêu cầu |
|---|---|
| **db** | Dùng PostgreSQL 17 image đã pin. Mount named volume vào /var/lib/postgresql/data. Healthcheck TCP nội bộ. Không publish 5432 ra host. |
| **bootstrap** | One-shot dùng cùng image app, chờ db healthy. Provision DB roles nếu thiếu, chạy alembic upgrade head, rồi seed lab nếu bật. Thoát 0 khi hoàn tất. Nếu migration/seed lỗi, thoát nonzero để API chưa start. Lặp lại an toàn. |
| **api** | Chờ bootstrap thành công. Uvicorn nghe 0.0.0.0:8000 trong container, chạy bằng user không phải root. Host publish mặc định 127.0.0.1:${APP_PORT:-8000}. Healthcheck gọi /health/ready. |
| **test** | Build target riêng cho unit/integration. Integration dùng role kiểm thử và chỉ nối vào DB test riêng. |
| **acceptance** | Service trong CI/test. Gọi API qua network Compose, dùng dữ liệu dành cho suite và không cần credential PostgreSQL. Xuất JUnit và exit code. |

Tách role quản trị/provision, role migration/schema owner và role runtime. Role runtime đọc các bảng cần thiết, chỉ ghi bảng nghiệp vụ được cấp và không có quyền DDL. Migration chạy với owner, cấp quyền explicit và mặc định phù hợp cho bảng mới. Chỉ bootstrap có credential provision. API chỉ mount credential runtime. Dùng Compose secrets từ file nằm ngoài Git và quyền file giới hạn. File .env chỉ cấu hình port, chế độ lab, tên project và đường dẫn secret. Bảo vệ cả bản sao secret/backup trên VPS. Nếu dùng POSTGRES_PASSWORD_FILE, đổi file secret trên volume đã khởi tạo cần quy trình xoay mật khẩu thật ở PostgreSQL.

Dockerfile pin base image và copy theo lớp dependency. Dùng build đa stage nếu cần compiler, runtime image bỏ test/build tool, có non-root USER. Cài Swagger assets đã pin tại build time hoặc vendor kèm license. Readiness chỉ đạt khi API truy vấn DB được. Log ra stdout/stderr. Không log email, request body hay Authorization. Phát hành source, lockfile, Dockerfile và compose.yaml đồng bộ.

### Cách chạy sau khi Codex implement

1. VPS có Docker Engine hỗ trợ Compose v2, Git hoặc bundle source, và dung lượng cho container image, volume, backup.
2. Clone repo vào thư mục dự án và tạo file cấu hình/secrets theo .env.example. Tạo tên project, port và các mật khẩu riêng. Đây là cấu hình một lần trên VPS.
3. Build và chạy stack. Bốn lệnh dưới đây gồm một lệnh triển khai và ba lệnh kiểm tra sau khi chạy.

~~~bash
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
docker compose logs --tail=100 bootstrap api
curl --fail --silent --show-error http://127.0.0.1:8000/health/ready
~~~

Stack chạy ở loopback mặc định. Truy cập từ máy giảng viên qua SSH tunnel, ví dụ bên dưới. Cho học viên truy cập qua mạng bằng reverse proxy HTTPS có xác thực hoặc private network. Có thể dùng proxy đã có trên VPS, hoặc profile/overlay Caddy nếu cần. Áp cùng chính sách truy cập cho /docs, /openapi.json, static assets và /api/v1. Auth ở proxy dùng HTTPS và mật khẩu đã hash, không đặt API key dùng chung trong Swagger UI. Bảo đảm cổng ứng dụng trực tiếp và DB không mở công khai.

~~~bash
ssh -L 8000:127.0.0.1:8000 user@VPS
~~~

Sau đó mở http://localhost:8000/docs. Nếu cần môi trường riêng cho từng người, cấp Compose project name và APP_PORT riêng. Mỗi project dùng volume riêng. Cấu hình proxy route/hostname riêng hoặc tunnel vào đúng port. Dùng một stack cho mỗi nhóm làm mặc định để cân bằng RAM VPS và cách ly dữ liệu.

### Cập nhật, backup và reset

- Dùng cùng project name khi deploy bản mới. Backup bằng pg_dump, xác minh restore sang stack thử riêng, rồi chạy Compose build/up. Dừng API trong cửa sổ update khi migration có thể xung đột với phiên bản API cũ. Một lần nâng lớn phiên bản PostgreSQL cần kế hoạch migration riêng với kiểm thử restore.
- Sau update, kiểm tra logs migration, readiness, OpenAPI và một lệnh GET mẫu. Rollback image cần schema tương thích hoặc dùng backup đã xác minh theo runbook.
- Tạo script/command quản trị để reset đúng DB lab. Yêu cầu xác nhận rõ project, chỉ cho phép ở chế độ lab và ghi log ai thực hiện nếu hệ thống vận hành chia sẻ. Dừng nhận request trong thời gian reset, rồi seed lại.
- Docker Compose down dùng để dừng stack và giữ volume. Chỉ xóa volume khi người vận hành chủ động bỏ dữ liệu và đã xác nhận.

## 7. Kế hoạch kiểm thử

### Lớp kiểm thử và dữ liệu

- **Unit.** pytest cho normalize email, validation quantity, phép tính tiền và chuyển trạng thái. Các test này chạy nhanh, không cần DB.
- **Integration.** Chạy SQLAlchemy/migration trên PostgreSQL 17 thật. Kiểm constraint, rollback, dữ liệu seed và đồng thời. Test constraint và rollback dùng transaction riêng. Test đồng thời dùng kết nối riêng và fixture dành riêng cho mỗi case.
- **Acceptance HTTP.** Dùng pytest + HTTPX gọi app đang chạy trong Compose. Dữ liệu test độc lập, dùng ID ngẫu nhiên cho ghi mới, fixture riêng cho các thao tác hủy/checkout. Test đọc lại qua HTTP để xác minh trạng thái đã lưu.
- **Contract và UI smoke.** Parse OpenAPI, kiểm schema và examples, thử /docs, assets, /openapi.json và ít nhất một Try it out trên trình duyệt. Lưu kết quả CI. Có thể dùng Playwright cho smoke này nếu repo đã có browser runner.

### Ma trận test bắt buộc

| Nhóm | Test cần có | Expected |
|---|---|---|
| **Products · API 1, 2** | List đủ fixture, filter theo SKU, SKU không tồn tại, lọc rỗng, đọc ID có hoặc không có, UUID sai. | 200 list có thứ tự, filter trả đúng product, mảng rỗng, 422, 200/404 và 422 tương ứng. |
| **Customers · API 3, 4** | Tạo hợp lệ rồi đọc lại, body thiếu, mail sai, name rỗng hoặc dài, email trùng khác hoa/thường, ID sai. | 201 + Location, GET 200, 422, 409, 404/422 tương ứng. |
| **Carts · API 5, 6** | Tạo giỏ hợp lệ, customer không tồn tại, đọc giỏ rỗng/đã có hàng/đã checkout, cart ID không có. | 201 với OPEN và tổng 0, 404, 200 đúng trạng thái, 404. |
| **Cart items · API 7** | Add, thay qty, gửi lặp, qty 0, 100, số thập phân hoặc chuỗi, product/cart không có, PUT vào cart đã checkout. | Một dòng với quantity mới, 422, 404, 409. |
| **Orders · API 8, 9** | Tạo thành công, checkout giỏ trống, checkout lần hai, đọc order theo ID, ID không có. | 201, snapshot khớp và cart CHECKED_OUT, 409 CART_EMPTY, 409 CART_ALREADY_CHECKED_OUT, GET 200/404. |
| **Cancel · API 10** | Hủy order PLACED, đọc lại, hủy lần hai, ID không có. | 200, timestamp và CANCELLED đã lưu, tổng tiền giữ nguyên, 409, 404. |
| **3 chains** | Chạy đủ A/B/C từ fixture sạch, lấy ID từ response của request trước. | Đúng 4 request cho mỗi chain, output được truyền qua request và assertion trạng thái/tổng tiền đạt. |
| **Concurrency** | Hai request tạo cùng email, hai checkout cùng cart, hai cancel cùng order, PUT đồng thời với checkout. | 201/409, 201/409 với đúng một order, 200/409, kết quả tuân theo thứ tự giữ lock và snapshot không lệch. |
| **Rollback** | Test integration gây lỗi sau insert order trước khi commit. | Không có order hoặc order items dở dang, cart vẫn OPEN. |
| **Fixtures và volume** | Chạy seed hai lần, restart API và DB, spin hai Compose projects, thử reset một lab. | Không thêm trùng, dữ liệu giữ qua restart, hai lab độc lập, reset trả đúng baseline. |
| **Contract và deploy** | Validate OpenAPI đủ 10 operation, unique operationId, examples và error schema, GET docs/assets, migration từ DB trống và bootstrap lại trên volume có dữ liệu. | Doc tải và gọi API cùng origin, schema khớp runtime, API healthy và dữ liệu được giữ. |

### Chạy CI và local test

CI sử dụng Compose project riêng, secret dành cho test, và volume riêng. Dùng cấu hình test để không publish API ra ngoài hoặc dùng port loopback dành riêng cho suite. Runner biết base URL nội bộ, chẳng hạn http://api:8000/api/v1. CI chạy unit trước. Sau đó start DB/bootstrap/API, chờ healthy, chạy integration, rồi chạy acceptance để lấy exit code. Cấu hình test tự tạo .env.test và secret dành riêng cho CI, có marker test để chặn ghép nhầm volume lab. Acceptance ghi dữ liệu qua HTTP và dùng fixture dành riêng được seed cho từng case. Khi fail, lưu logs, report, OpenAPI và SHA. Dọn stack test sau khi giữ artifact.

~~~bash
docker compose -p minishop-test --env-file .env.test -f compose.yaml -f compose.test.yaml run --rm --no-deps test pytest tests/unit
docker compose -p minishop-test --env-file .env.test -f compose.yaml -f compose.test.yaml up -d --build --wait api
docker compose -p minishop-test --env-file .env.test -f compose.yaml -f compose.test.yaml run --rm --no-deps test pytest tests/integration
docker compose -p minishop-test --env-file .env.test -f compose.yaml -f compose.test.yaml run --rm --no-deps acceptance
~~~

Dùng cùng service name và cấu hình test trong README, CI và lệnh mẫu. Nếu dùng DB phục vụ lớp, test suite destructive phải từ chối chạy. Post-deploy smoke trên VPS chỉ kiểm health, docs, OpenAPI và GET dữ liệu mẫu. Chạy đủ chuỗi ghi trên stack smoke/nhóm thử với volume riêng.

## 8. Handoff cho Codex

> Implement Mini Shop từ plan này. Bắt đầu bằng việc kiểm repo hiện tại, thiết lập FastAPI + PostgreSQL + Docker Compose, rồi làm từng chặng. Hoàn thành 10 operation và 3 chain đúng contract. Dùng PostgreSQL thật cho DB/HTTP/concurrency tests. Cung cấp Dockerfile, Compose, Alembic, seed/reset, CI, Swagger UI, test report và README cho VPS. Từ checkout sạch, chạy Docker Compose, chạy suite rồi ghi rõ lệnh đã chạy, kết quả và vấn đề còn lại. Dùng credential mẫu dưới dạng tên hoặc đường dẫn secret. Giữ thao tác triển khai lên server trong phạm vi quyền được cấp.

### Definition of Done

- Một lệnh Compose dựng được DB có volume, chạy bootstrap, rồi API healthy.
- OpenAPI xuất được và Swagger UI gọi thử được API. Có 10 operation thực hành độc lập và ba chain bốn bước.
- Suite unit, PostgreSQL integration, HTTP acceptance, concurrency và contract đều đạt. Báo cáo gắn với commit.
- Hai nhóm thử có dữ liệu riêng. Restart giữ dữ liệu. Reset trả về fixture sạch cho nhóm được chọn.
- VPS runbook có quy trình cấu hình một lần, khởi động, cập nhật, smoke, backup/restore và rollback. DB không publish ra Internet, tài liệu và API dùng cùng chính sách truy cập.

### Tài liệu chính thức

- [Docker Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/) và [Compose up](https://docs.docker.com/reference/cli/docker/compose/up/).
- [PostgreSQL 17 locking](https://www.postgresql.org/docs/17/explicit-locking.html) và [Postgres Docker Official Image](https://hub.docker.com/_/postgres).
- [FastAPI OpenAPI và Swagger UI](https://fastapi.tiangolo.com/tutorial/first-steps/) và [host Swagger assets cùng ứng dụng](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/).
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) và [Caddy basic authentication](https://caddyserver.com/docs/caddyfile/directives/basic_auth).

