# customer-service — data model (`customer_db`)

## customers
| Column | Type | Notes |
|--------|------|-------|
| id | varchar(32) PK | |
| user_id | varchar(64) unique | auth user id (JWT `sub`) |
| email | varchar(254) | copied from the JWT, not user-supplied |
| full_name | varchar(120) | |
| date_of_birth | date | immutable after creation (support process to change — open question) |
| phone | varchar(16) | E.164 |
| address_line, city, state | varchar | |
| postal_code | varchar(6) | Indian PIN |
| country | varchar(2) | `IN` |
| occupation_class | varchar(8) | LOW / MEDIUM / HIGH |
| smoker | bool | |
| created_at, updated_at | timestamptz | |

`age` is computed on read (Asia/Kolkata business date), never stored.

## KYC

`customers` gains `kyc_status` (NOT_STARTED / PENDING / VERIFIED / REJECTED), `kyc_message`, `kyc_updated_at`
(added in place on start-up for existing databases).

### kyc_documents
| Column | Type | Notes |
|--------|------|-------|
| id | varchar(32) PK | |
| customer_id / user_id | FK / varchar | owner |
| doc_type | PAN, AADHAAR, PASSPORT, DRIVING_LICENCE, VOTER_ID | |
| slot | PAN or ID_PROOF | the newest upload per slot counts; older ones are `superseded` |
| filename, content_type, size_bytes, blob_name | | original file in Blob container `insurance-kyc` (private) |
| read_method | text / pdf-text / ocr / none | |
| status | VERIFIED / REJECTED / NEEDS_REVIEW | |
| message, checks | text, JSON | shown to the customer |
| masked_number | varchar(24) | last 4 characters only |
| number_hash | varchar(64) | HMAC-SHA256(KYC_HASH_KEY, type + number): duplicate detection without storing the number |
| extracted, keywords_found, flags, ai_notes, ai_model | JSON / text | staff only |
| reviewed_by, reviewed_at, review_reason | | human decision |

Never stored: the full ID number, the OCR text.

## Events
Publishes `customer.created`, `customer.updated`, `kyc.verified`, `kyc.rejected`, `kyc.needs_review`.
