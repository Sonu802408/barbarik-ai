from typing import Any, Dict, Optional


class BarbarikError(Exception):
    """Base domain exception for BARBARIK AI."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "BARBARIK_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


class NotFoundError(BarbarikError):
    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} '{identifier}' was not found.",
            status_code=404,
            code="NOT_FOUND",
            details={"resource": resource, "identifier": identifier},
        )


class ConflictError(BarbarikError):
    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=409, code="CONFLICT")


class UnauthorizedError(BarbarikError):
    def __init__(self, message: str = "Authentication credentials are invalid or missing.") -> None:
        super().__init__(message=message, status_code=401, code="UNAUTHORIZED")


class ForbiddenError(BarbarikError):
    def __init__(self, message: str = "You do not have permission to access this resource.") -> None:
        super().__init__(message=message, status_code=403, code="FORBIDDEN")


class ValidationError(BarbarikError):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, status_code=422, code="VALIDATION_ERROR", details=details)


class ServiceUnavailableError(BarbarikError):
    def __init__(self, message: str, code: str = "SERVICE_UNAVAILABLE", details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, status_code=503, code=code, details=details)
