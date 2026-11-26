package com.ssafy.kimpplanner.controller;

import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ModelAttribute;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.model.dto.Page;
import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanRequest;
import com.ssafy.kimpplanner.model.dto.PlanSaveResult;
import com.ssafy.kimpplanner.model.dto.PlanSearchCondition;
import com.ssafy.kimpplanner.model.service.PlanService;
import com.ssafy.kimpplanner.security.dto.CustomUserDetails;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.responses.ApiResponses;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

@RestController
@RequestMapping("/api/v1/plans")
@RequiredArgsConstructor
@Tag(name = "plans", description = "송금 계획 저장 · 조회 · 동적 검색/페이징 · 수정 · 삭제 (JWT 인증 필요)")
public class PlanController {
	private final PlanService service;

	@PostMapping
	@Operation(summary = "계획 저장", description = "로그인한 사용자의 송금 계획을 저장한다. 같은 날짜에 겹치는 계획이 있어도 저장하고 overlaps 로 알린다.")
	@ApiResponses({
			@ApiResponse(responseCode = "201", description = "계획 저장 성공"),
			@ApiResponse(responseCode = "400", description = "입력값 오류"),
			@ApiResponse(responseCode = "401", description = "인증 필요")
	})
	public ResponseEntity<PlanSaveResult> create(
			@AuthenticationPrincipal CustomUserDetails user,
			@Validated @RequestBody PlanRequest req) {
		return ResponseEntity.status(HttpStatus.CREATED).body(service.create(user.getMno(), req));
	}

	@GetMapping
	@Operation(summary = "내 계획 전체 조회", description = "로그인한 사용자의 송금 계획 목록을 날짜·시간 순으로 반환한다.")
	public List<Plan> list(@AuthenticationPrincipal CustomUserDetails user) {
		return service.listByMember(user.getMno());
	}

	@GetMapping("/search")
	@Operation(summary = "계획 동적 검색 및 페이징",
			description = "코인(symbol/symbols), 방향(direction), 기간(fromDate~toDate), 키워드(keyword)로 동적 검색하고 페이징 결과를 반환한다.")
	public Page<Plan> search(
			@AuthenticationPrincipal CustomUserDetails user,
			@ModelAttribute PlanSearchCondition condition,
			@RequestParam(defaultValue = "false") boolean all) {
		return service.search(condition, user.getMno(), user.isAdmin(), all);
	}

	@GetMapping("/{id}")
	@Operation(summary = "계획 단건 조회", description = "본인 소유(또는 관리자)의 송금 계획을 반환한다.")
	public Plan get(@AuthenticationPrincipal CustomUserDetails user, @PathVariable long id) {
		return service.get(id, user.getMno(), user.isAdmin());
	}

	@GetMapping("/{id}/detail")
	@Operation(summary = "계획 상세 조회 (작성자 JOIN)", description = "MyBatis N:1 association 조인으로 계획과 작성자 정보를 함께 반환한다.")
	public Plan detail(@AuthenticationPrincipal CustomUserDetails user, @PathVariable long id) {
		return service.getDetail(id, user.getMno(), user.isAdmin());
	}

	@PutMapping("/{id}")
	@Operation(summary = "계획 수정 (낙관적 잠금)",
			description = "version 이 최신이 아니면 409 PLAN_CONFLICT 와 최신 계획(current)을 돌려준다.")
	public PlanSaveResult update(
			@AuthenticationPrincipal CustomUserDetails user,
			@PathVariable long id,
			@Validated @RequestBody PlanRequest req) {
		return service.update(id, user.getMno(), user.isAdmin(), req);
	}

	@DeleteMapping("/{id}")
	@Operation(summary = "계획 삭제", description = "본인 소유(또는 관리자)의 송금 계획을 삭제한다.")
	public ResponseEntity<Void> delete(@AuthenticationPrincipal CustomUserDetails user, @PathVariable long id) {
		service.delete(id, user.getMno(), user.isAdmin());
		return ResponseEntity.noContent().build();
	}
}
