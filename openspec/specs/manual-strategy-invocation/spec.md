# manual-strategy-invocation Specification

## Purpose
定义 viewer 中由用户显式触发的手动策略调用能力，约束能力开关、API 校验、状态错误字段和前端入口，避免手动策略被离线自动规划链路误触发。

## Requirements
### Requirement: Viewer MUST expose manual strategy invocation capability
viewer MUST expose whether manual strategy invocation is available through a machine-readable capability flag. The frontend MUST use this capability to decide whether to render the active strategy entry point.

#### Scenario: Material supports manual strategy invocation
- **WHEN** the backend returns viewer material details and manual strategy invocation is enabled
- **THEN** the response includes a capability that marks manual strategy invocation as available
- **AND** the frontend can render the active strategy entry point without probing whether the API exists

#### Scenario: Manual strategy invocation is disabled
- **WHEN** manual strategy invocation is disabled for the viewer
- **THEN** the response marks the capability as unavailable
- **AND** the frontend does not render active strategy actions for the material

### Requirement: Manual strategy invocation MUST be initiated by explicit frontend action
The system MUST execute manual-only strategies only after the frontend sends an explicit user-triggered invocation request or a future system_b on-demand trigger explicitly calls the same strategy service. The offline assembly strategy planner MUST NOT automatically select manual-only strategies.

#### Scenario: User triggers a manual strategy
- **WHEN** the user clicks a frontend active strategy action for a supported anchor
- **THEN** the frontend sends a manual strategy invocation request with the selected strategy name and anchor
- **AND** the backend starts only the requested strategy

#### Scenario: system_b can reuse on-demand strategy service
- **WHEN** a future system_b workflow determines that a learner may not understand the current material
- **THEN** system_b can call the same on-demand strategy service through an explicit trigger
- **AND** the strategy remains outside offline LLM-A automatic assembly planning

#### Scenario: Offline planner sees a manual-only strategy
- **WHEN** offline strategy planning or automatic strategy selection runs
- **THEN** the planner does not select manual-only strategies
- **AND** no `drawing_explanation` image generation call is made by the offline assembly flow

### Requirement: Manual strategy invocation API MUST validate strategy names and anchors
The backend MUST provide a manual strategy invocation API that accepts a strategy name, material key, anchor, optional selected text, and optional drawing instructions or user intent. The API MUST allow only whitelisted manual strategies and MUST reject anchors that cannot be resolved in the current material.

#### Scenario: Supported strategy and valid anchor
- **WHEN** the frontend invokes a whitelisted manual strategy with a resolvable material anchor
- **THEN** the backend accepts the request
- **AND** the response identifies the strategy, anchor, status, and result payload

#### Scenario: Unsupported strategy
- **WHEN** the frontend invokes a strategy name that is not whitelisted for manual invocation
- **THEN** the backend rejects the request with a clear unsupported strategy error
- **AND** no model call is attempted

#### Scenario: Invalid anchor
- **WHEN** the frontend invokes a manual strategy with a material key or anchor that cannot be resolved
- **THEN** the backend rejects the request with a clear invalid anchor error
- **AND** no model call is attempted

### Requirement: Manual strategy results MUST report stable status and error fields
Manual strategy invocation responses MUST expose stable status and error fields so the frontend can render loading, success, failure, retry, and disabled states without parsing provider-specific errors.

#### Scenario: Manual strategy succeeds
- **WHEN** a manual strategy completes successfully
- **THEN** the response status is `success`
- **AND** the response includes a typed result payload for the requested strategy
- **AND** the response includes whether the result came from cache when caching is implemented

#### Scenario: Manual strategy fails
- **WHEN** a manual strategy cannot complete because of configuration, model, timeout, invalid input, or unsupported upstream capability
- **THEN** the response or HTTP error includes a stable error code
- **AND** the frontend can display a user-readable failure state without exposing raw provider exceptions

### Requirement: Manual strategy frontend MUST use a restrained active strategy entry point
The frontend MUST render manual strategies as an active strategy entry point in the section toolbar for supported sections. The entry point MUST be compact, stateful, and consistent with the existing viewer UI, and MUST not obscure the reading flow.

#### Scenario: Active strategy entry point appears near a supported section
- **WHEN** a section supports manual strategy invocation
- **THEN** the frontend shows a compact active strategy control in that section's toolbar
- **AND** the control exposes the available manual strategy actions

#### Scenario: User adds drawing instructions
- **WHEN** the user chooses the drawing explanation action from a section toolbar
- **THEN** the frontend allows the user to enter optional drawing instructions before submitting
- **AND** those instructions are sent with the manual strategy invocation request

#### Scenario: Manual strategy is running
- **WHEN** the user triggers a manual strategy action
- **THEN** the frontend shows an in-context pending state for that anchor
- **AND** the user can continue reading surrounding content

#### Scenario: Manual strategy fails in the frontend
- **WHEN** a manual strategy invocation fails
- **THEN** the frontend shows an in-context error state and retry affordance
- **AND** existing section, cite, slide, quiz, question, and text polishing interactions remain usable
