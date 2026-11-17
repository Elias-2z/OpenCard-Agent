"""Rejected response metadata, separate from accepted design artifacts."""

from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.internal import PortError

from .types import AgentRole, ModelResponse


class AgentOutputError(PortError):
    def __init__(
        self,
        role: AgentRole,
        stage: str,
        diagnostics: tuple[ContractDiagnostic, ...],
        response: ModelResponse,
        code: str = "INVALID_AGENT_OUTPUT",
    ) -> None:
        super().__init__(code, "Agent response failed validation", diagnostics=diagnostics)
        self.role = role
        self.stage = stage
        self.response = response
