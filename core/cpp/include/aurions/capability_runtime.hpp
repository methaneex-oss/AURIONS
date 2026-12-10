#pragma once

#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

struct sqlite3;

namespace aurions {

struct RuntimeCapabilityDescriptor {
    std::string capability_ref;
    std::string executor_ref;
    std::string privacy_scope;
    std::string descriptor_json;
};

struct CapabilityInvocationRequest {
    std::string capability_ref;
    std::string query;
    std::string arguments_json;
};

struct CapabilityInvocationRecord {
    std::string invocation_id;
    std::string capability_ref;
    std::string owner_ref;
    std::string decision_ref;
    std::string status;
    std::string request_evidence_refs_json;
    std::string result_json;
    std::string result_evidence_refs_json;
    std::string error_code;
};

class CapabilityRuntimeStore final {
public:
    explicit CapabilityRuntimeStore(const std::filesystem::path& database_path);
    ~CapabilityRuntimeStore();

    CapabilityRuntimeStore(const CapabilityRuntimeStore&) = delete;
    CapabilityRuntimeStore& operator=(const CapabilityRuntimeStore&) = delete;

    [[nodiscard]] std::vector<RuntimeCapabilityDescriptor> discover(std::string_view query, int sensitivity) const;
    [[nodiscard]] std::string begin_invocation(
        const std::string& capability_ref,
        const std::string& owner_ref,
        const std::string& decision_ref,
        const std::string& arguments_json,
        const std::string& request_evidence_refs_json,
        int sensitivity);
    void complete_invocation(
        const std::string& invocation_id,
        const std::string& result_json,
        const std::string& result_evidence_refs_json);
    void fail_invocation(const std::string& invocation_id, const std::string& error_code);
    [[nodiscard]] std::optional<CapabilityInvocationRecord> get_invocation(
        const std::string& invocation_id) const;

    [[nodiscard]] static bool is_explicit_public_memory_request(std::string_view query);
    [[nodiscard]] static std::optional<CapabilityInvocationRequest>
    parse_provider_response(std::string_view response);

private:
    sqlite3* db_{};
};

}  // namespace aurions
