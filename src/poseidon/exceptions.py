"""Excepciones compartidas de Poseidón."""

from __future__ import annotations


class PoseidonError(Exception):
    """Error controlado que puede presentarse directamente al usuario."""


class InputValidationError(PoseidonError):
    """Una fase, una ruta o un archivo de entrada no es válido."""


class GateError(PoseidonError):
    """La compuerta de validación impide ejecutar una fase TDD."""


class ScopeViolationError(PoseidonError):
    """El scope gate en modo enforce detectó escrituras fuera de alcance."""


class TestEvidenceError(PoseidonError):
    """La evidencia TDD no pudo verificarse en modo enforce."""

    __test__ = False


class PolicyViolationError(PoseidonError):
    """Una política en modo enforce bloqueó o reprobó un run."""


class CompletionError(PoseidonError):
    """LiteLLM no pudo generar una respuesta utilizable."""


class ArtifactSaveError(PoseidonError):
    """No se pudo guardar un artefacto o un metadato generado por una fase."""


class ArtifactValidationError(PoseidonError):
    """Una respuesta de fase no cumple el contrato de su artefacto."""


class IllegalTransitionError(PoseidonError):
    """Intento de transición de estado no permitida."""


class ConfigError(RuntimeError):
    """La configuración YAML es inválida o inconsistente."""


class ConfigValidationError(ConfigError):
    """Un valor de configuración tiene un tipo o formato inválido."""


class DelegationError(RuntimeError):
    """Un CLI local no pudo ejecutar el prompt o devolvió una salida inválida."""