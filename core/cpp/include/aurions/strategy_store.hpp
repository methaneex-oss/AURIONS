#pragma once

#include <cstddef>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

struct sqlite3;

namespace aurions {

struct StrategyChoice {
    std::string prediction_id;
    std::string context_ref;
    std::string strategy_ref;
    double posterior_success_probability{};
    double selection_score{};
    // Combined evidence drives the posterior and UCB score. Local and
    // transferred counts remain separate so decision traces expose provenance.
    std::int64_t successes{};
    std::int64_t trials{};
    std::int64_t local_successes{};
    std::int64_t local_trials{};
    std::int64_t transferred_successes{};
    std::int64_t transferred_trials{};
    std::string selection_basis;
};

struct StrategyCapability {
    std::string capability_ref;
    std::string description;
    std::string executor_ref;
    std::string execution_kind;
    std::string privacy_scope;
    std::int64_t minimum_evidence{};
};

struct StrategyDescriptor {
    std::string strategy_ref;
    std::string display_name;
    std::string instruction;
    std::string scope;
};

struct StrategyOutcome {
    std::string prediction_id;
    std::string experience_id;
    std::string context_ref;
    std::string strategy_ref;
    std::string outcome;
    std::string evaluation_result;
    double predicted_success_probability{};
    double brier_score{};
};

class StrategyStore final {
public:
    explicit StrategyStore(const std::filesystem::path& database_path);
    ~StrategyStore();

    StrategyStore(const StrategyStore&) = delete;
    StrategyStore& operator=(const StrategyStore&) = delete;

    // Discover persisted capabilities whose evidence and privacy preconditions hold.
    [[nodiscard]] std::vector<StrategyCapability> discover_capabilities(
        std::size_t evidence_count, int sensitivity);

    // Persistent, query-conditioned strategy catalog. Discovered descriptors
    // are executed through the real cognition provider path, not test-only code.
    void register_strategy(
        const std::string& strategy_ref,
        const std::string& display_name,
        const std::string& instruction,
        const std::vector<std::string>& keywords,
        const std::string& scope = "any");

    [[nodiscard]] std::vector<StrategyDescriptor> discover_strategies(
        const std::string& query,
        const std::string& context_ref,
        std::size_t limit = 20) const;

    [[nodiscard]] StrategyChoice choose(
        const std::string& context_ref,
        std::vector<std::string> strategy_refs);

    [[nodiscard]] StrategyOutcome record_outcome(
        const std::string& prediction_id,
        const std::string& experience_id,
        const std::string& outcome);

    void cancel_prediction(const std::string& prediction_id);
    void validate_public_prediction(const std::string& prediction_id) const;

private:
    sqlite3* db_{};
};

}  // namespace aurions
