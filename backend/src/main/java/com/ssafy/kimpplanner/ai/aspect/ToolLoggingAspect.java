package com.ssafy.kimpplanner.ai.aspect;

import java.util.Arrays;
import java.util.stream.Collectors;

import org.aspectj.lang.ProceedingJoinPoint;
import org.aspectj.lang.annotation.Around;
import org.aspectj.lang.annotation.Aspect;
import org.springframework.ai.chat.model.ToolContext;
import org.springframework.stereotype.Component;

import lombok.extern.slf4j.Slf4j;

/**
 * Spring AI @Tool 호출 관측 AOP.
 *
 * 도구별 소요 시간과 성공/실패를 일관되게 기록하되,
 * 인증 주체(mno, isAdmin)가 담긴 ToolContext 원본은 로그에 노출하지 않고 마스킹한다.
 */
@Slf4j
@Aspect
@Component
public class ToolLoggingAspect {

	@Around("@annotation(org.springframework.ai.tool.annotation.Tool)")
	public Object observeToolExecution(ProceedingJoinPoint pjp) throws Throwable {
		String method = pjp.getSignature().toShortString();
		String safeArgs = Arrays.stream(pjp.getArgs())
				.map(arg -> arg instanceof ToolContext ? "ToolContext[masked]" : String.valueOf(arg))
				.collect(Collectors.joining(", "));

		long started = System.nanoTime();
		log.debug("[Tool Call Start] {} args=[{}]", method, safeArgs);
		try {
			Object result = pjp.proceed();
			long elapsedMs = (System.nanoTime() - started) / 1_000_000;
			log.info("[Tool Call OK] {} elapsed={}ms", method, elapsedMs);
			return result;
		} catch (Throwable ex) {
			long elapsedMs = (System.nanoTime() - started) / 1_000_000;
			log.warn("[Tool Call Fail] {} elapsed={}ms error={}", method, elapsedMs, ex.getClass().getSimpleName());
			throw ex;
		}
	}
}
