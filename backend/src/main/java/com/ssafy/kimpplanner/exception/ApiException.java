package com.ssafy.kimpplanner.exception;

import org.springframework.http.HttpStatus;

/** 화면에 보여 줄 수 있는 실패. code 는 화면 분기용, detail 은 사용자 안내 문장 (내부 오류 상세는 넣지 않는다) */
public class ApiException extends RuntimeException {
	private final HttpStatus status;
	private final String code;
	private final transient Object current;

	public ApiException(HttpStatus status, String code, String detail) {
		this(status, code, detail, null);
	}

	public ApiException(HttpStatus status, String code, String detail, Object current) {
		super(detail);
		this.status = status;
		this.code = code;
		this.current = current;
	}

	public HttpStatus getStatus() { return status; }
	public String getCode() { return code; }
	public Object getCurrent() { return current; }
}
