package com.ssafy.kimpplanner.controller;

import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.util.UriComponentsBuilder;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.gateway.AiGatewayService;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/** 김프 현황 표 · 코인 차트 (공개 읽기 전용). 화면 왼쪽 시세 패널이 부른다 */
@RestController
@RequestMapping("/api/v1/market")
@RequiredArgsConstructor
@Tag(name = "market", description = "김프 현황 표 · 가격과 김프 차트 (공개 API)")
public class MarketController {
	private final AiGatewayService gateway;

	@GetMapping(produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "김프 현황 표 조회")
	public String overview(@RequestParam(defaultValue = "20") int limit) {
		return gateway.market("?limit=" + Math.max(1, Math.min(60, limit)));
	}

	@GetMapping(value = "/{symbol}/chart", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "코인 가격 · 김프 · 볼린저 · RSI 차트 조회")
	public String chart(@PathVariable String symbol, @RequestParam(defaultValue = "24H") String period,
			@RequestParam(defaultValue = "20") int bbPeriod, @RequestParam(defaultValue = "2.0") double bbK,
			@RequestParam(defaultValue = "14") int rsiPeriod) {
		if (!symbol.matches("[A-Za-z0-9]{1,15}")) {
			throw new ApiException(HttpStatus.BAD_REQUEST, "BAD_REQUEST", "코인 심볼 형식이 올바르지 않습니다.");
		}
		String q = UriComponentsBuilder.newInstance().path("/" + symbol.toUpperCase() + "/chart")
				.queryParam("period", period).queryParam("bb_period", bbPeriod).queryParam("bb_k", bbK)
				.queryParam("rsi_period", rsiPeriod).build().toUriString();
		return gateway.market(q);
	}
}
