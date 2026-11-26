package com.ssafy.kimpplanner.exception;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import io.jsonwebtoken.JwtException;

/**
 * 전역 REST 예외 처리 (FW_10_rest_lab ProblemDetail + FW_13_JWT_lab JwtException 패턴).
 * RFC 7807 ProblemDetail 에 code (및 current) 속성을 함께 담아 프론트엔드·클라이언트 분기와 호환된다.
 */
@RestControllerAdvice
public class GlobalRestExceptionHandler {
	private static final Logger log = LoggerFactory.getLogger(GlobalRestExceptionHandler.class);

	@ExceptionHandler(ApiException.class)
	public ResponseEntity<ProblemDetail> api(ApiException e) {
		ProblemDetail pd = problem(e.getStatus(), e.getCode(), e.getMessage());
		if (e.getCurrent() != null) {
			pd.setProperty("current", e.getCurrent());
		}
		ResponseEntity.BodyBuilder res = ResponseEntity.status(e.getStatus());
		if (e.getStatus() == HttpStatus.SERVICE_UNAVAILABLE || e.getStatus() == HttpStatus.TOO_MANY_REQUESTS) {
			res.header("Retry-After", "5");
		}
		return res.body(pd);
	}

	@ExceptionHandler(JwtException.class)
	public ResponseEntity<ProblemDetail> jwt(JwtException e) {
		log.debug("[JWT 검증 오류] {}", e.getMessage());
		return ResponseEntity.status(HttpStatus.UNAUTHORIZED)
				.body(problem(HttpStatus.UNAUTHORIZED, "TOKEN_ERROR", "유효하지 않거나 만료된 토큰입니다."));
	}

	@ExceptionHandler(AccessDeniedException.class)
	public ResponseEntity<ProblemDetail> denied(AccessDeniedException e) {
		return ResponseEntity.status(HttpStatus.FORBIDDEN)
				.body(problem(HttpStatus.FORBIDDEN, "FORBIDDEN", "이 요청을 수행할 권한이 없습니다."));
	}

	@ExceptionHandler(DataIntegrityViolationException.class)
	public ResponseEntity<ProblemDetail> integrity(DataIntegrityViolationException e) {
		log.warn("데이터 무결성 위반: {}", e.getMostSpecificCause().getMessage());
		return ResponseEntity.status(HttpStatus.CONFLICT)
				.body(problem(HttpStatus.CONFLICT, "DATA_CONFLICT", "중복되었거나 저장할 수 없는 데이터입니다."));
	}

	@ExceptionHandler(MethodArgumentNotValidException.class)
	public ResponseEntity<ProblemDetail> invalid(MethodArgumentNotValidException e) {
		String detail = e.getBindingResult().getFieldErrors().stream()
				.map(f -> f.getField() + ": " + f.getDefaultMessage()).findFirst().orElse("입력값이 올바르지 않습니다.");
		return ResponseEntity.badRequest().body(problem(HttpStatus.BAD_REQUEST, "BAD_REQUEST", detail));
	}

	@ExceptionHandler(HttpMessageNotReadableException.class)
	public ResponseEntity<ProblemDetail> unreadable(HttpMessageNotReadableException e) {
		return ResponseEntity.badRequest()
				.body(problem(HttpStatus.BAD_REQUEST, "BAD_REQUEST", "요청 본문 형식이 올바르지 않습니다."));
	}

	@ExceptionHandler(Exception.class)
	public ResponseEntity<ProblemDetail> unknown(Exception e) {
		if (e instanceof ErrorResponse er) {
			int status = er.getStatusCode().value();
			HttpStatus httpStatus = HttpStatus.resolve(status);
			if (httpStatus == null) httpStatus = HttpStatus.BAD_REQUEST;
			String code = status == 404 ? "NOT_FOUND" : status == 405 ? "METHOD_NOT_ALLOWED" : "BAD_REQUEST";
			String detail = status == 404 ? "없는 경로입니다." : status == 405 ? "지원하지 않는 요청 방식입니다." : "요청을 처리할 수 없습니다.";
			return ResponseEntity.status(status).body(problem(httpStatus, code, detail));
		}
		log.error("처리하지 못한 오류", e);
		return ResponseEntity.internalServerError()
				.body(problem(HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL", "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요."));
	}

	private static ProblemDetail problem(HttpStatus status, String code, String detail) {
		ProblemDetail pd = ProblemDetail.forStatusAndDetail(status, detail);
		pd.setProperty("code", code);
		return pd;
	}
}
