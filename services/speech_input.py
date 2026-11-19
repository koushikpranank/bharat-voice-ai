from fastapi import HTTPException


class RecognitionIssue(HTTPException):
    """A valid audio request with no usable microphone/speech signal."""
    def __init__(self, code: str, message: str):
        super().__init__(422, message)
        self.code = code
