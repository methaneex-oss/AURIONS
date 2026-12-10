#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

struct sqlite3;

namespace aurions {

struct StrategyUtilityProfile {
    std::string strategy_ref;
    double success_value{};
    double failure_cost{};
    double resource_cost{};
};

struct StrategyGoalContext {
    std::string goal_id;
    int revision{};
    double priority{};
    double attention_score{};
    std::vector<StrategyUtilityProfile> utility_profiles;
};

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
    std::string goal_id;
    int goal_revision{};
    double goal_priority{};
    double goal_attention_score{};
    double goal_expected_utility{};
};

struct StrategyCapability {
    std::string capability_ref;
    std::string description;
    std::string executor_ref;
    std::string execution_kind;
    std::string privacy_scope;
    std::int64_t minimum_evidence{};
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

    [[nodiscard]] StrategyChoice choose(
        const std::string& context_ref,
        std::vector<std::string> strategy_refs,
        const std::optional<StrategyGoalContext>& goal_context = std::nullopt);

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
