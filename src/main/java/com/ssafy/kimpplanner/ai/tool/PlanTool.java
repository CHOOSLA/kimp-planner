package com.ssafy.kimpplanner.ai.tool;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.ai.chat.model.ToolContext;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.ai.dto.ToolResult;
import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.model.dto.Page;
import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanRequest;
import com.ssafy.kimpplanner.model.dto.PlanSaveResult;
import com.ssafy.kimpplanner.model.dto.PlanSearchCondition;
import com.ssafy.kimpplanner.model.service.PlanService;

import lombok.RequiredArgsConstructor;

/**
 * 송금 계획 도메인 Tool (Spring @Service 직접 결합 + ToolContext 인증 격리).
 *
 * 기존 FastAPI 구조에서는 AI 서버가 Authorization 헤더를 받아 Spring /api/v1/plans 를 HTTP 로
 * 되부르는 이중 네트워크·권한 재검증 구조였다. Spring AI 통합 후에는 Spring Security 에서
 * 검증된 mno/isAdmin 을 ToolContext 로만 주입해 LLM 의 사용자 식별자 변조를 원천 차단하고,
 * PlanService(@Transactional · SELECT FOR UPDATE · 겹침 감지)를 빈 직접 호출로 재사용한다.
 */
@Component
@RequiredArgsConstructor
public class PlanTool {

	public static final String CTX_MNO = "mno";
	public static final String CTX_IS_ADMIN = "isAdmin";

	private final PlanService planService;

	@Tool(description = """
			현재 로그인한 사용자의 저장된 송금 계획 목록 전체를 날짜·시간 순으로 조회한다.
			사용자가 "내 송금 계획 보여줘", "저장한 계획 확인해줘"라고 물을 때 호출한다.
			""")
	public ToolResult<Map<String, Object>> listMyPlans(ToolContext toolContext) {
		Integer mno = extractMno(toolContext);
		if (mno == null) {
			return ToolResult.fail("UNAUTHORIZED", "인증된 사용자 정보(mno)가 ToolContext 에 없어 계획을 조회할 수 없습니다.");
		}
		List<Plan> plans = planService.listByMember(mno);
		Map<String, Object> data = new LinkedHashMap<>();
		data.put("count", plans.size());
		data.put("plans", plans);
		return ToolResult.ok(data);
	}

	@Tool(description = """
			현재 로그인한 사용자의 송금 계획을 코인(symbol), 방향(direction), 기간(fromDate~toDate), 키워드로 검색한다.
			""")
	public ToolResult<Map<String, Object>> searchMyPlans(
			@ToolParam(description = "코인 심볼 예: XRP", required = false) String symbol,
			@ToolParam(description = "송금 방향: to_foreign 또는 to_domestic", required = false) String direction,
			@ToolParam(description = "시작 날짜 YYYY-MM-DD", required = false) String fromDate,
			@ToolParam(description = "종료 날짜 YYYY-MM-DD", required = false) String toDate,
			@ToolParam(description = "제목·메모 키워드", required = false) String keyword,
			ToolContext toolContext) {
		Integer mno = extractMno(toolContext);
		if (mno == null) {
			return ToolResult.fail("UNAUTHORIZED", "인증된 사용자 정보(mno)가 ToolContext 에 없어 계획을 검색할 수 없습니다.");
		}
		boolean isAdmin = extractIsAdmin(toolContext);

		PlanSearchCondition cond = new PlanSearchCondition();
		cond.setSymbol(symbol == null || symbol.isBlank() ? null : symbol.strip().toUpperCase());
		cond.setDirection(direction == null || direction.isBlank() ? null : direction.strip());
		cond.setFromDate(fromDate == null || fromDate.isBlank() ? null : fromDate.strip());
		cond.setToDate(toDate == null || toDate.isBlank() ? null : toDate.strip());
		cond.setKeyword(keyword == null || keyword.isBlank() ? null : keyword.strip());

		Page<Plan> page = planService.search(cond, mno, isAdmin, false);
		Map<String, Object> data = new LinkedHashMap<>();
		data.put("total_items", page.getTotalItems());
		data.put("plans", page.getList());
		return ToolResult.ok(data);
	}

	@Tool(description = """
			사용자가 명시적으로 송금 계획 저장·확정·등록을 요청했을 때만 호출한다.
			PlanService 의 트랜잭션(SELECT FOR UPDATE)을 직접 실행해 계획을 저장하고,
			같은 날 시간이 겹치는 기존 계획(overlaps)이 있으면 함께 반환한다.
			""")
	public ToolResult<PlanSaveResult> createTransferPlan(
			@ToolParam(description = "계획 제목 예: XRP 국내→해외 송금") String title,
			@ToolParam(description = "코인 심볼 예: XRP") String symbol,
			@ToolParam(description = "방향: to_foreign(국내→해외) 또는 to_domestic(해외→국내)") String direction,
			@ToolParam(description = "송금 금액(원화, 없으면 null)", required = false) Long amountKrw,
			@ToolParam(description = "송금 예정일 YYYY-MM-DD") String planDate,
			@ToolParam(description = "시작 시각 HH:MM") String startTime,
			@ToolParam(description = "종료 시각 HH:MM") String endTime,
			@ToolParam(description = "참고 김프(%, 없으면 null)", required = false) Double premiumPct,
			@ToolParam(description = "메모 (없으면 null)", required = false) String memo,
			ToolContext toolContext) {
		Integer mno = extractMno(toolContext);
		if (mno == null) {
			return ToolResult.fail("UNAUTHORIZED", "인증된 사용자 정보(mno)가 ToolContext 에 없어 계획을 저장할 수 없습니다.");
		}
		if (title == null || title.isBlank() || symbol == null || symbol.isBlank()
				|| direction == null || (!"to_foreign".equals(direction) && !"to_domestic".equals(direction))
				|| planDate == null || !planDate.matches("\\d{4}-\\d{2}-\\d{2}")
				|| startTime == null || !startTime.matches("\\d{2}:\\d{2}")
				|| endTime == null || !endTime.matches("\\d{2}:\\d{2}")) {
			return ToolResult.fail("BAD_ARGUMENT",
					"계획 저장에는 제목, 코인 심볼, 방향(to_foreign|to_domestic), 날짜(YYYY-MM-DD), 시작·종료 시각(HH:MM)이 모두 필요합니다.");
		}

		try {
			PlanRequest req = new PlanRequest(
					title.strip(),
					symbol.strip().toUpperCase(),
					direction,
					amountKrw,
					planDate.strip(),
					startTime.strip(),
					endTime.strip(),
					premiumPct,
					memo == null || memo.isBlank() ? "Spring AI 대화에서 저장" : memo.strip(),
					null);
			PlanSaveResult saved = planService.create(mno, req);
			return ToolResult.ok(saved);
		} catch (ApiException e) {
			return ToolResult.fail(e.getCode(), e.getMessage());
		}
	}

	private static Integer extractMno(ToolContext ctx) {
		if (ctx == null || ctx.getContext() == null) return null;
		Object val = ctx.getContext().get(CTX_MNO);
		if (val instanceof Number n) return n.intValue();
		return null;
	}

	private static boolean extractIsAdmin(ToolContext ctx) {
		if (ctx == null || ctx.getContext() == null) return false;
		Object val = ctx.getContext().get(CTX_IS_ADMIN);
		return Boolean.TRUE.equals(val);
	}
}
