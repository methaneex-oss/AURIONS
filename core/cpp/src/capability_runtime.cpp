#include "aurions/capability_runtime.hpp"

#include <sqlite3.h>

#include <algorithm>
#include <array>
#include <charconv>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <iomanip>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>

namespace aurions {
namespace {

constexpr const char* kMemorySearchRef = "capability:memory.search";
constexpr const char* kMemorySearchExecutor = "builtin:memory_search";
constexpr const char* kMemoryRememberRef = "capability:memory.remember.public";
constexpr const char* kMemoryRememberExecutor = "builtin:memory_record_public";
constexpr const char* kCallPrefix = "AURIONS_CAPABILITY_CALL_V1\n";

const char* memory_search_descriptor() {
    return R"json({
      "descriptor_schema_version":"1.0",
      "interface":{
        "invocation_contract_ref":"urn:aurions:capability:memory.search:1",
        "input_schema_ref":"urn:aurions:schema:capability-memory-search-input:1",
        "output_schema_ref":"urn:aurions:schema:capability-memory-search-output:1",
        "transport":"in-process",
        "provider_api_version":"1"
      },
      "preconditions":[
        {"predicate_ref":"urn:aurions:precondition:memory-store-available:1","state":"satisfied","scope":{"store":"owner-local"},"evidence_refs":[]},
        {"predicate_ref":"urn:aurions:precondition:public-evidence-only:1","state":"satisfied","scope":{"sensitivity":0},"evidence_refs":[]},
        {"predicate_ref":"urn:aurions:precondition:bounded-query:1","state":"satisfied","scope":{"max_query_bytes":4096},"evidence_refs":[]}
      ],
      "effects":[
        {"effect_type":"read-memory-evidence","target_scope":"owner-local-public-memory","impact":{"description":"Returns bounded, provenance-linked public observations, representations and evidence-backed beliefs."},"data_access":["read"],"side_effects":[],"reversibility":"not_applicable"}
      ],
      "platform_requirements":[],
      "constraints":{"availability":"verified","fixture_only":false,"privacy_scope":"public_only"},
      "risk_facts":[{"fact_type":"data-access","value":"read-only public evidence in the current owner database","evidence_refs":[]}],
      "execution":{"timeout_ms":5000,"cancellation":"cooperative","idempotency":"idempotent","retry_semantics":"safe_read_retry","uncertain_outcome_semantics":"Read-only retrieval can be repeated; returned evidence remains attributed and may be stale."},
      "verification":{"strategy":"validate-evidence-references","postconditions":["Every returned evidence reference resolves to an active record in the same owner database.","No non-public record is included in the provider result."],"evidence_sources":["memory_context_builder","belief_store"],"limitations":["Retrieval relevance is lexical and does not establish truth."]},
      "resource_profile":{"estimates":{"cpu":"bounded lexical search","memory":"bounded by max_items and max_bytes","storage":"no writes to memory records","network":"none","battery":"not measured","duration":"bounded local query"},"uncertainty":{"basis":"bounded local execution; target Android timing not yet measured"}},
      "lifecycle":{"status":"verified","first_discovered_at":"2026-12-09T00:00:00Z","last_verified_at":"2026-12-09T00:00:00Z","expires_at":null,"invalidation_reason":null},
      "provenance":{"source_id":"aurions.builtin.memory-search","discovery_method":"compiled-adapter-registration","evidence_refs":[],"device_context":{"platform":"portable-local-runtime"},"collector_version":"aurions-capability-runtime-v1","observed_at":"2026-12-09T00:00:00Z"},
      "extensions":{"authority_scope":"owner-read-only","bounded_result_items":8,"bounded_result_bytes":4096}
    })json";
}

const char* memory_remember_descriptor() {
    return R"json({
      "descriptor_schema_version":"1.0",
      "interface":{
        "invocation_contract_ref":"urn:aurions:capability:memory.remember.public:1",
        "input_schema_ref":"urn:aurions:schema:capability-memory-remember-input:1",
        "output_schema_ref":"urn:aurions:schema:capability-memory-remember-output:1",
        "transport":"in-process",
        "provider_api_version":"1"
      },
      "preconditions":[
        {"predicate_ref":"urn:aurions:precondition:explicit-public-memory-request:1","state":"satisfied","scope":{"accepted_prefixes":["Remember this public:","Save this public:","Store this public:"]},"evidence_refs":[]},
        {"predicate_ref":"urn:aurions:precondition:public-context-only:1","state":"satisfied","scope":{"sensitivity":0},"evidence_refs":[]},
        {"predicate_ref":"urn:aurions:precondition:exact-user-content:1","state":"satisfied","scope":{"provider_rewrite":false},"evidence_refs":[]},
        {"predicate_ref":"urn:aurions:precondition:bounded-query:1","state":"satisfied","scope":{"max_query_bytes":4096},"evidence_refs":[]}
      ],
      "effects":[
        {"effect_type":"persist-user-explicit-memory","target_scope":"owner-local-public-memory","impact":{"description":"Persists the exact user query only after an explicit public-memory directive; no provider-authored summary is stored."},"data_access":["write"],"side_effects":["creates one experience record"],"reversibility":"subject_to_memory_retention_policy"}
      ],
      "platform_requirements":[],
      "constraints":{"availability":"verified","fixture_only":false,"privacy_scope":"public_only"},
      "risk_facts":[{"fact_type":"data-write","value":"exact user-authored text is stored in owner-local public memory","evidence_refs":[]}],
      "execution":{"timeout_ms":null,"cancellation":"not_supported","idempotency":"not_idempotent","retry_semantics":"no_automatic_retry","uncertain_outcome_semantics":"A process failure after persistence but before receipt may leave the memory record stored; the user can search for it before retrying."},
      "verification":{"strategy":"validate-persisted-experience-reference","postconditions":["The exact user query is stored as one active sensitivity-zero experience.","The returned experience reference resolves in the same owner database."],"evidence_sources":["experience_store","capability_invocation_receipt"],"limitations":["Only explicit public-memory directives are accepted; private memory write is not supported by this capability."]},
      "resource_profile":{"estimates":{"cpu":"bounded local SQLite insert","memory":"bounded by 4096 query bytes","storage":"one experience record","network":"none","battery":"not measured","duration":"local database write"},"uncertainty":{"basis":"SQLite write duration depends on device and lock contention."}},
      "lifecycle":{"status":"verified","first_discovered_at":"2026-12-10T00:00:00Z","last_verified_at":"2026-12-10T00:00:00Z","expires_at":null,"invalidation_reason":null},
      "provenance":{"source_id":"aurions.builtin.memory-remember-public","discovery_method":"compiled-adapter-registration","evidence_refs":[],"device_context":{"platform":"portable-local-runtime"},"collector_version":"aurions-capability-runtime-v1","observed_at":"2026-12-10T00:00:00Z"},
      "extensions":{"authority_scope":"owner-explicit-public-write","max_content_bytes":4096}
    })json";
}

void check(int rc, sqlite3* db, const char* operation) {
    if (rc != SQLITE_OK && rc != SQLITE_DONE && rc != SQLITE_ROW) {
        throw std::runtime_error(std::string(operation) + ": " + sqlite3_errmsg(db));
    }
}

class Statement final {
public:
    Statement(sqlite3* db, const char* sql) : db_(db) {
        check(sqlite3_prepare_v2(db_, sql, -1, &stmt_, nullptr), db_, "prepare capability statement");
    }
    ~Statement() { if (stmt_) sqlite3_finalize(stmt_); }
    sqlite3_stmt* get() const noexcept { return stmt_; }
private:
    sqlite3* db_{};
    sqlite3_stmt* stmt_{};
};

class Transaction final {
public:
    explicit Transaction(sqlite3* db) : db_(db) {
        char* error = nullptr;
        const int rc = sqlite3_exec(db_, "BEGIN IMMEDIATE", nullptr, nullptr, &error);
        if (rc != SQLITE_OK) {
            const std::string message = error ? error : sqlite3_errmsg(db_);
            sqlite3_free(error);
            throw std::runtime_error("begin capability transaction: " + message);
        }
    }
    ~Transaction() {
        if (!committed_) sqlite3_exec(db_, "ROLLBACK", nullptr, nullptr, nullptr);
    }
    void commit() {
        char* error = nullptr;
        const int rc = sqlite3_exec(db_, "COMMIT", nullptr, nullptr, &error);
        if (rc != SQLITE_OK) {
            const std::string message = error ? error : sqlite3_errmsg(db_);
            sqlite3_free(error);
            throw std::runtime_error("commit capability transaction: " + message);
        }
        committed_ = true;
    }
private:
    sqlite3* db_{};
    bool committed_{};
};

void bind_text(sqlite3_stmt* stmt, int index, const std::string& value) {
    if (sqlite3_bind_text(stmt, index, value.c_str(), static_cast<int>(value.size()), SQLITE_TRANSIENT) != SQLITE_OK)
        throw std::runtime_error("could not bind capability text");
}

std::string column_text(sqlite3_stmt* stmt, int column) {
    const auto* value = sqlite3_column_text(stmt, column);
    return value ? reinterpret_cast<const char*>(value) : "";
}

std::int64_t now_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

std::string make_uuid() {
    std::array<unsigned char, 16> bytes{};
    std::random_device random;
    for (auto& byte : bytes) byte = static_cast<unsigned char>(random());
    bytes[6] = static_cast<unsigned char>((bytes[6] & 0x0f) | 0x40);
    bytes[8] = static_cast<unsigned char>((bytes[8] & 0x3f) | 0x80);
    std::ostringstream out;
    out << std::hex << std::setfill('0');
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        out << std::setw(2) << static_cast<unsigned>(bytes[i]);
        if (i == 3 || i == 5 || i == 7 || i == 9) out << '-';
    }
    return out.str();
}


bool query_requests_memory_search(std::string_view query) {
    std::string normalized;
    normalized.reserve(query.size());
    for (const unsigned char ch : query)
        normalized.push_back(static_cast<char>(ch < 128 ? std::tolower(ch) : ch));
    constexpr std::array<std::string_view, 7> retrieval_intents{
        "search", "find", "retrieve", "look up", "recall", "memory capability invocation",
        "what did i tell you"
    };
    return std::any_of(retrieval_intents.begin(), retrieval_intents.end(),
        [&](std::string_view intent) { return normalized.find(intent) != std::string::npos; });
}

bool query_requests_memory_remember(std::string_view query) {
    std::string normalized;
    normalized.reserve(query.size());
    for (const unsigned char ch : query)
        normalized.push_back(static_cast<char>(ch < 128 ? std::tolower(ch) : ch));
    constexpr std::array<std::string_view, 3> prefixes{
        "remember this public:", "save this public:", "store this public:"
    };
    return std::any_of(prefixes.begin(), prefixes.end(),
        [&](std::string_view prefix) { return normalized.starts_with(prefix); });
}

bool json_is_valid(sqlite3* db, const std::string& value) {
    Statement statement(db, "SELECT json_valid(?1)");
    bind_text(statement.get(), 1, value);
    const int rc = sqlite3_step(statement.get());
    check(rc, db, "validate capability JSON");
    return sqlite3_column_int(statement.get(), 0) == 1;
}

std::string normalize_uuid_hex(std::string_view value) {
    if (value.size() != 36) throw std::invalid_argument("capability evidence reference UUID is malformed");
    std::string result;
    result.reserve(32);
    for (std::size_t i = 0; i < value.size(); ++i) {
        const unsigned char ch = static_cast<unsigned char>(value[i]);
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (ch != '-') throw std::invalid_argument("capability evidence reference UUID is malformed");
            continue;
        }
        if (!std::isxdigit(ch))
            throw std::invalid_argument("capability evidence reference UUID is malformed");
        result.push_back(static_cast<char>(std::tolower(ch)));
    }
    if (result.size() != 32)
        throw std::invalid_argument("capability evidence reference UUID is malformed");
    return result;
}

void validate_evidence_refs(sqlite3* db, const std::string& refs_json) {
    Statement root(db, "SELECT json_type(?1)");
    bind_text(root.get(), 1, refs_json);
    check(sqlite3_step(root.get()), db, "inspect capability evidence reference array");
    if (column_text(root.get(), 0) != "array")
        throw std::invalid_argument("capability evidence references must be a JSON array");

    Statement entries(db, "SELECT type,value FROM json_each(?1)");
    bind_text(entries.get(), 1, refs_json);
    std::size_t count = 0;
    while (true) {
        const int rc = sqlite3_step(entries.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db, "read capability evidence references");
        if (++count > 128)
            throw std::invalid_argument("capability evidence reference count exceeds 128");
        if (column_text(entries.get(), 0) != "text")
            throw std::invalid_argument("capability evidence reference must be a string");
        const std::string ref = column_text(entries.get(), 1);
        bool resolved = false;

        if (ref.starts_with("experience:")) {
            const auto id = normalize_uuid_hex(std::string_view(ref).substr(11));
            Statement lookup(db, R"sql(
              SELECT 1 FROM experiences
              WHERE lower(hex(experience_id))=?1
                AND retention_state='active' AND sensitivity=0
            )sql");
            bind_text(lookup.get(), 1, id);
            const int found = sqlite3_step(lookup.get());
            check(found, db, "resolve public capability experience reference");
            resolved = found == SQLITE_ROW;
        } else if (ref.starts_with("representation:")) {
            const auto id = normalize_uuid_hex(std::string_view(ref).substr(15));
            Statement lookup(db, R"sql(
              SELECT 1 FROM representations r
              JOIN experiences e ON e.experience_id=r.experience_id
              WHERE lower(hex(r.representation_id))=?1
                AND e.retention_state='active' AND e.sensitivity=0
            )sql");
            bind_text(lookup.get(), 1, id);
            const int found = sqlite3_step(lookup.get());
            check(found, db, "resolve public capability representation reference");
            resolved = found == SQLITE_ROW;
        } else if (ref.starts_with("belief:")) {
            const auto separator = ref.rfind(':');
            if (separator <= 7 || separator + 1 >= ref.size())
                throw std::invalid_argument("capability belief reference is malformed");
            const auto id = normalize_uuid_hex(std::string_view(ref).substr(7, separator - 7));
            int revision{};
            const auto revision_text = std::string_view(ref).substr(separator + 1);
            const auto parsed = std::from_chars(
                revision_text.data(), revision_text.data() + revision_text.size(), revision);
            if (parsed.ec != std::errc{} || parsed.ptr != revision_text.data() + revision_text.size() ||
                revision < 1)
                throw std::invalid_argument("capability belief revision reference is malformed");
            Statement lookup(db, R"sql(
              SELECT 1
              FROM beliefs b
              JOIN knowledge_items k ON k.knowledge_id=b.knowledge_id
              JOIN belief_revisions r ON r.belief_id=b.belief_id
              WHERE lower(hex(b.belief_id))=?1
                AND r.revision_number=?2
                AND r.revision_number=(
                  SELECT max(latest.revision_number)
                  FROM belief_revisions latest WHERE latest.belief_id=b.belief_id
                )
                AND k.status='active'
                AND EXISTS (
                  SELECT 1
                  FROM belief_revision_evidence x
                  JOIN evidence_items e ON e.evidence_id=x.evidence_id
                  JOIN experiences source ON source.experience_id=e.source_experience_id
                  WHERE x.revision_id=r.revision_id
                    AND source.retention_state='active' AND source.sensitivity=0
                )
                AND NOT EXISTS (
                  SELECT 1
                  FROM belief_revisions historical
                  JOIN belief_revision_evidence x ON x.revision_id=historical.revision_id
                  JOIN evidence_items e ON e.evidence_id=x.evidence_id
                  LEFT JOIN experiences source ON source.experience_id=e.source_experience_id
                  WHERE historical.belief_id=b.belief_id
                    AND (source.experience_id IS NULL OR
                         source.retention_state<>'active' OR source.sensitivity<>0)
                )
            )sql");
            bind_text(lookup.get(), 1, id);
            sqlite3_bind_int(lookup.get(), 2, revision);
            const int found = sqlite3_step(lookup.get());
            check(found, db, "resolve public capability belief revision reference");
            resolved = found == SQLITE_ROW;
        } else {
            throw std::invalid_argument("capability evidence reference has an unsupported type");
        }

        if (!resolved)
            throw std::invalid_argument("capability evidence reference does not resolve to active public owner-local evidence");
    }
}

}  // namespace

CapabilityRuntimeStore::CapabilityRuntimeStore(const std::filesystem::path& database_path) {
    const std::string path = database_path.string();
    const int rc = sqlite3_open_v2(path.c_str(), &db_,
        SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX, nullptr);
    if (rc != SQLITE_OK) {
        const std::string message = db_ ? sqlite3_errmsg(db_) : "could not allocate SQLite handle";
        if (db_) sqlite3_close(db_);
        db_ = nullptr;
        throw std::runtime_error("open capability runtime store: " + message);
    }
    sqlite3_busy_timeout(db_, 5000);
    char* pragma_error = nullptr;
    const int pragma_rc = sqlite3_exec(db_, "PRAGMA foreign_keys=ON", nullptr, nullptr, &pragma_error);
    if (pragma_rc != SQLITE_OK) {
        const std::string message = pragma_error ? pragma_error : sqlite3_errmsg(db_);
        sqlite3_free(pragma_error);
        sqlite3_close(db_);
        db_ = nullptr;
        throw std::runtime_error("enable capability runtime foreign keys: " + message);
    }
    const char* schema = R"sql(
      CREATE TABLE IF NOT EXISTS capability_descriptors (
        capability_ref TEXT PRIMARY KEY,
        executor_ref TEXT NOT NULL,
        privacy_scope TEXT NOT NULL CHECK(privacy_scope IN ('any','public_only')),
        lifecycle_status TEXT NOT NULL CHECK(lifecycle_status IN ('discovered','verified','invalidated','expired')),
        active INTEGER NOT NULL CHECK(active IN (0,1)),
        descriptor_json TEXT NOT NULL CHECK(json_valid(descriptor_json)),
        created_at_ms INTEGER NOT NULL,
        updated_at_ms INTEGER NOT NULL
      ) STRICT;
      CREATE TABLE IF NOT EXISTS capability_invocations (
        invocation_id TEXT PRIMARY KEY,
        capability_ref TEXT NOT NULL REFERENCES capability_descriptors(capability_ref),
        owner_ref TEXT NOT NULL,
        decision_ref TEXT NOT NULL,
        arguments_json TEXT NOT NULL CHECK(json_valid(arguments_json)),
        request_evidence_refs_json TEXT NOT NULL CHECK(json_valid(request_evidence_refs_json)),
        status TEXT NOT NULL CHECK(status IN ('running','completed','failed','cancelled')),
        result_json TEXT CHECK(result_json IS NULL OR json_valid(result_json)),
        result_evidence_refs_json TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(result_evidence_refs_json)),
        error_code TEXT,
        started_at_ms INTEGER NOT NULL,
        completed_at_ms INTEGER,
        CHECK((status='running' AND completed_at_ms IS NULL) OR
              (status IN ('completed','failed','cancelled') AND completed_at_ms IS NOT NULL))
      ) STRICT;
      CREATE INDEX IF NOT EXISTS idx_capability_invocations_owner_time
        ON capability_invocations(owner_ref,started_at_ms DESC);
      CREATE INDEX IF NOT EXISTS idx_capability_invocations_descriptor_status
        ON capability_invocations(capability_ref,status,started_at_ms DESC);
    )sql";
    char* error = nullptr;
    const int schema_rc = sqlite3_exec(db_, schema, nullptr, nullptr, &error);
    if (schema_rc != SQLITE_OK) {
        const std::string message = error ? error : sqlite3_errmsg(db_);
        sqlite3_free(error);
        throw std::runtime_error("initialize capability runtime schema: " + message);
    }

    const std::string descriptor = memory_search_descriptor();
    Statement insert(db_, R"sql(
      INSERT OR IGNORE INTO capability_descriptors
        (capability_ref,executor_ref,privacy_scope,lifecycle_status,active,descriptor_json,created_at_ms,updated_at_ms)
      VALUES(?1,?2,'public_only','verified',1,?3,?4,?4)
    )sql");
    bind_text(insert.get(), 1, kMemorySearchRef);
    bind_text(insert.get(), 2, kMemorySearchExecutor);
    bind_text(insert.get(), 3, descriptor);
    sqlite3_bind_int64(insert.get(), 4, now_ms());
    check(sqlite3_step(insert.get()), db_, "register memory search capability");

    Statement verify(db_, R"sql(
      SELECT executor_ref,privacy_scope,lifecycle_status,active,descriptor_json
      FROM capability_descriptors WHERE capability_ref=?1
    )sql");
    bind_text(verify.get(), 1, kMemorySearchRef);
    check(sqlite3_step(verify.get()), db_, "verify built-in memory search descriptor");
    if (column_text(verify.get(), 0) != kMemorySearchExecutor ||
        column_text(verify.get(), 1) != "public_only" ||
        column_text(verify.get(), 2) != "verified" ||
        sqlite3_column_int(verify.get(), 3) != 1 ||
        column_text(verify.get(), 4) != descriptor) {
        throw std::runtime_error("built-in memory search descriptor does not match its trusted adapter contract");
    }

    const std::string remember_descriptor = memory_remember_descriptor();
    Statement remember_insert(db_, R"sql(
      INSERT OR IGNORE INTO capability_descriptors
        (capability_ref,executor_ref,privacy_scope,lifecycle_status,active,descriptor_json,created_at_ms,updated_at_ms)
      VALUES(?1,?2,'public_only','verified',1,?3,?4,?4)
    )sql");
    bind_text(remember_insert.get(), 1, kMemoryRememberRef);
    bind_text(remember_insert.get(), 2, kMemoryRememberExecutor);
    bind_text(remember_insert.get(), 3, remember_descriptor);
    sqlite3_bind_int64(remember_insert.get(), 4, now_ms());
    check(sqlite3_step(remember_insert.get()), db_, "register explicit public memory capability");

    Statement remember_verify(db_, R"sql(
      SELECT executor_ref,privacy_scope,lifecycle_status,active,descriptor_json
      FROM capability_descriptors WHERE capability_ref=?1
    )sql");
    bind_text(remember_verify.get(), 1, kMemoryRememberRef);
    check(sqlite3_step(remember_verify.get()), db_, "verify explicit public memory descriptor");
    if (column_text(remember_verify.get(), 0) != kMemoryRememberExecutor ||
        column_text(remember_verify.get(), 1) != "public_only" ||
        column_text(remember_verify.get(), 2) != "verified" ||
        sqlite3_column_int(remember_verify.get(), 3) != 1 ||
        column_text(remember_verify.get(), 4) != remember_descriptor) {
        throw std::runtime_error("explicit public memory descriptor does not match its trusted adapter contract");
    }
}

CapabilityRuntimeStore::~CapabilityRuntimeStore() {
    if (db_) sqlite3_close(db_);
}

std::vector<RuntimeCapabilityDescriptor> CapabilityRuntimeStore::discover(std::string_view query, int sensitivity) const {
    std::vector<RuntimeCapabilityDescriptor> result;
    Statement statement(db_, R"sql(
      SELECT capability_ref,executor_ref,privacy_scope,descriptor_json
      FROM capability_descriptors
      WHERE active=1 AND lifecycle_status='verified'
        AND (privacy_scope='any' OR (?1=0 AND privacy_scope='public_only'))
      ORDER BY capability_ref
    )sql");
    sqlite3_bind_int(statement.get(), 1, sensitivity);
    while (true) {
        const int rc = sqlite3_step(statement.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db_, "discover capabilities");
        const auto capability_ref = column_text(statement.get(), 0);
        if (capability_ref == kMemorySearchRef && !query_requests_memory_search(query))
            continue;
        if (capability_ref == kMemoryRememberRef && !query_requests_memory_remember(query))
            continue;
        result.push_back(RuntimeCapabilityDescriptor{
            capability_ref, column_text(statement.get(), 1),
            column_text(statement.get(), 2), column_text(statement.get(), 3)});
    }
    return result;
}

std::string CapabilityRuntimeStore::begin_invocation(
    const std::string& capability_ref,
    const std::string& owner_ref,
    const std::string& decision_ref,
    const std::string& arguments_json,
    const std::string& request_evidence_refs_json,
    int sensitivity) {
    if (owner_ref.empty() || decision_ref.empty() || arguments_json.empty())
        throw std::invalid_argument("capability invocation identity is invalid");
    Transaction transaction(db_);
    if (!json_is_valid(db_, arguments_json) || !json_is_valid(db_, request_evidence_refs_json))
        throw std::invalid_argument("capability invocation JSON is invalid");
    validate_evidence_refs(db_, request_evidence_refs_json);
    Statement descriptor(db_, R"sql(
      SELECT executor_ref,privacy_scope,lifecycle_status,active
      FROM capability_descriptors WHERE capability_ref=?1
    )sql");
    bind_text(descriptor.get(), 1, capability_ref);
    const int descriptor_rc = sqlite3_step(descriptor.get());
    if (descriptor_rc == SQLITE_DONE) throw std::runtime_error("capability descriptor is not registered");
    check(descriptor_rc, db_, "read capability descriptor");
    const auto executor = column_text(descriptor.get(), 0);
    const auto scope = column_text(descriptor.get(), 1);
    const bool allowlisted =
        (capability_ref == kMemorySearchRef && executor == kMemorySearchExecutor) ||
        (capability_ref == kMemoryRememberRef && executor == kMemoryRememberExecutor);
    if (sqlite3_column_int(descriptor.get(), 3) != 1 || column_text(descriptor.get(), 2) != "verified" ||
        (scope == "public_only" && sensitivity != 0) || !allowlisted) {
        throw std::runtime_error("capability preconditions or allowlisted executor check failed");
    }
    const std::string id = make_uuid();
    Statement insert(db_, R"sql(
      INSERT INTO capability_invocations
        (invocation_id,capability_ref,owner_ref,decision_ref,arguments_json,
         request_evidence_refs_json,status,started_at_ms)
      VALUES(?1,?2,?3,?4,?5,?6,'running',?7)
    )sql");
    bind_text(insert.get(), 1, id);
    bind_text(insert.get(), 2, capability_ref);
    bind_text(insert.get(), 3, owner_ref);
    bind_text(insert.get(), 4, decision_ref);
    bind_text(insert.get(), 5, arguments_json);
    bind_text(insert.get(), 6, request_evidence_refs_json);
    sqlite3_bind_int64(insert.get(), 7, now_ms());
    check(sqlite3_step(insert.get()), db_, "begin capability invocation");
    transaction.commit();
    return id;
}

void CapabilityRuntimeStore::complete_invocation(
    const std::string& invocation_id,
    const std::string& result_json,
    const std::string& result_evidence_refs_json) {
    Transaction transaction(db_);
    if (!json_is_valid(db_, result_json) || !json_is_valid(db_, result_evidence_refs_json))
        throw std::invalid_argument("capability result JSON is invalid");
    validate_evidence_refs(db_, result_evidence_refs_json);
    Statement update(db_, R"sql(
      UPDATE capability_invocations SET status='completed',result_json=?2,
        result_evidence_refs_json=?3,completed_at_ms=?4
      WHERE invocation_id=?1 AND status='running'
    )sql");
    bind_text(update.get(), 1, invocation_id);
    bind_text(update.get(), 2, result_json);
    bind_text(update.get(), 3, result_evidence_refs_json);
    sqlite3_bind_int64(update.get(), 4, now_ms());
    check(sqlite3_step(update.get()), db_, "complete capability invocation");
    if (sqlite3_changes(db_) != 1) throw std::runtime_error("capability invocation was not in running state");
    transaction.commit();
}

void CapabilityRuntimeStore::fail_invocation(const std::string& invocation_id, const std::string& error_code) {
    Statement update(db_, R"sql(
      UPDATE capability_invocations SET status='failed',error_code=?2,completed_at_ms=?3
      WHERE invocation_id=?1 AND status='running'
    )sql");
    bind_text(update.get(), 1, invocation_id);
    bind_text(update.get(), 2, error_code);
    sqlite3_bind_int64(update.get(), 3, now_ms());
    check(sqlite3_step(update.get()), db_, "fail capability invocation");
    if (sqlite3_changes(db_) != 1) throw std::runtime_error("capability invocation was not in running state");
}

std::optional<CapabilityInvocationRecord> CapabilityRuntimeStore::get_invocation(
    const std::string& invocation_id) const {
    Statement query(db_, R"sql(
      SELECT invocation_id,capability_ref,owner_ref,decision_ref,status,
             request_evidence_refs_json,coalesce(result_json,''),result_evidence_refs_json,coalesce(error_code,'')
      FROM capability_invocations WHERE invocation_id=?1
    )sql");
    bind_text(query.get(), 1, invocation_id);
    const int rc = sqlite3_step(query.get());
    if (rc == SQLITE_DONE) return std::nullopt;
    check(rc, db_, "read capability invocation");
    return CapabilityInvocationRecord{
        column_text(query.get(), 0), column_text(query.get(), 1), column_text(query.get(), 2),
        column_text(query.get(), 3), column_text(query.get(), 4), column_text(query.get(), 5),
        column_text(query.get(), 6), column_text(query.get(), 7), column_text(query.get(), 8)};
}

bool CapabilityRuntimeStore::is_explicit_public_memory_request(std::string_view query) {
    return query_requests_memory_remember(query);
}

std::optional<CapabilityInvocationRequest> CapabilityRuntimeStore::parse_provider_response(
    std::string_view response) {
    if (!response.starts_with(kCallPrefix)) return std::nullopt;
    const std::string json(response.substr(std::char_traits<char>::length(kCallPrefix)));
    sqlite3* db = nullptr;
    if (sqlite3_open(":memory:", &db) != SQLITE_OK) {
        if (db) sqlite3_close(db);
        throw std::runtime_error("could not initialize capability call parser");
    }
    try {
        Statement statement(db, R"sql(
          SELECT json_valid(?1),json_type(?1),json_extract(?1,'$.type'),
                 json_extract(?1,'$.capability_ref'),json_type(?1,'$.arguments'),
                 json_extract(?1,'$.arguments.query'),json_extract(?1,'$.arguments'),
                 (SELECT count(*) FROM json_each(?1)),
                 (SELECT count(*) FROM json_each(?1,'$.arguments'))
        )sql");
        bind_text(statement.get(), 1, json);
        const int rc = sqlite3_step(statement.get());
        check(rc, db, "parse capability call");
        if (sqlite3_column_int(statement.get(), 0) != 1 ||
            column_text(statement.get(), 1) != "object" ||
            column_text(statement.get(), 2) != "capability_invocation" ||
            column_text(statement.get(), 4) != "object" ||
            sqlite3_column_int(statement.get(), 7) != 3 ||
            sqlite3_column_int(statement.get(), 8) != 1 ||
            sqlite3_column_type(statement.get(), 3) != SQLITE_TEXT ||
            sqlite3_column_type(statement.get(), 5) != SQLITE_TEXT) {
            throw std::invalid_argument("provider capability invocation envelope is malformed");
        }
        const std::string capability_ref = column_text(statement.get(), 3);
        const std::string query = column_text(statement.get(), 5);
        const std::string arguments_json = column_text(statement.get(), 6);
        if (capability_ref.empty() || query.empty() || query.size() > 4096 ||
            arguments_json.empty()) {
            throw std::invalid_argument("provider capability invocation arguments are out of bounds");
        }
        sqlite3_close_v2(db);
        return CapabilityInvocationRequest{capability_ref, query, arguments_json};
    } catch (...) {
        sqlite3_close_v2(db);
        throw;
    }
}

}  // namespace aurions
