package com.ssafy.kimpplanner.ai.tool;

import java.util.List;
import java.util.Map;

import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.ai.dto.ToolResult;
import com.ssafy.kimpplanner.ai.service.ExchangeMarketService;

import lombok.RequiredArgsConstructor;

/**
 * 실시간 시세·김프·입출금·거래소 공지 조회 Tool.
 */
@Component
@RequiredArgsConstructor
public class MarketTool {

	private final ExchangeMarketService marketService;

	@Tool(description = """
			빗썸 원화가와 바이낸스 USDT가, 원/달러 기준환율로 코인별 김프(%) 후보를 계산한다.
			송금할 코인을 아직 정하지 않았거나 특정 코인의 현재 김프를 확인할 때 가장 먼저 호출한다.
			symbols를 주면 해당 코인만, 비우면 빗썸 24시간 거래대금 상위 limit개를 반환한다.
			""")
	public ToolResult<Map<String, Object>> getPremiumCandidates(
			@ToolParam(description = "조회할 코인 심볼 목록 예: [\"XRP\", \"SOL\"]. 전체 상위 조회면 null", required = false) List<String> symbols,
			@ToolParam(description = "거래대금 상위 조회 개수 (1~100, 기본 10)", required = false) Integer limit,
			@ToolParam(description = "재계획 시 이미 확인한 코인 심볼 제외 목록", required = false) List<String> exclude,
			@ToolParam(description = "송금 예정일 YYYY-MM-DD (비우면 오늘 시세)", required = false) String targetDate) {
		return marketService.getPremiumCandidates(symbols, limit, exclude, targetDate);
	}

	@Tool(description = """
			후보 코인을 실제로 옮길 수 있는지 판단하기 전에 호출한다.
			빗썸의 네트워크별 입금·출금 가능 여부와 현재 걸린 투자 경보 목록을 반환한다.
			""")
	public ToolResult<Map<String, Object>> getTransferStatus(
			@ToolParam(description = "조회할 코인 심볼 예: XRP, BTC") String symbol) {
		return marketService.getTransferStatus(symbol);
	}

	@Tool(description = """
			사용자가 공지·점검·입출금 중단·상장/유의 소식을 묻거나 추천 코인의 최근 공지를 확인할 때 호출한다.
			빗썸 최근 공지 20건에서 코인 심볼 또는 키워드가 포함된 공지를 검색한다.
			""")
	public ToolResult<Map<String, Object>> searchExchangeNotices(
			@ToolParam(description = "검색할 코인 심볼 예: XRP", required = false) String symbol,
			@ToolParam(description = "검색할 한글/영문 키워드 예: 입출금, 점검", required = false) String keyword) {
		return marketService.searchExchangeNotices(symbol, keyword);
	}
}
