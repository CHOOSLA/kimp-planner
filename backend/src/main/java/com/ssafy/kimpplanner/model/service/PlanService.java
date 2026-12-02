package com.ssafy.kimpplanner.model.service;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.model.dao.MemberDao;
import com.ssafy.kimpplanner.model.dao.PlanDao;
import com.ssafy.kimpplanner.model.dto.Page;
import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanRequest;
import com.ssafy.kimpplanner.model.dto.PlanSaveResult;
import com.ssafy.kimpplanner.model.dto.PlanSearchCondition;

import lombok.RequiredArgsConstructor;

/**
 * 계획 관리 (F3015 · F3016 + MySQL/MyBatis + 소유자 기반 인가)
 *
 * 동시성 (MySQL InnoDB)
 * - 저장: 트랜잭션 시작 시 회원 행을 SELECT ... FOR UPDATE 로 잠가 동일 사용자의 동시 저장을 직렬화한다.
 *   같은 시각에 겹치는 두 계획이 동시에 들어와도 나중 트랜잭션은 앞 트랜잭션의 삽입 결과를 반드시 겹침으로 감지한다.
 * - 수정: version 이 읽어 간 값과 같을 때만 바꾼다(낙관적 잠금). 그사이 다른 탭·대화가 먼저 고쳤으면 409 와 최신 값을 돌려준다.
 */
@Service
@RequiredArgsConstructor
public class PlanService {
	private static final DateTimeFormatter TS = DateTimeFormatter.ISO_OFFSET_DATE_TIME;
	private static final ZoneId KST = ZoneId.of("Asia/Seoul");

	private final PlanDao planDao;
	private final MemberDao memberDao;

	@Transactional
	public PlanSaveResult create(int mno, PlanRequest req) {
		memberDao.lockByMno(mno);
		Plan plan = toPlan(req, new Plan());
		plan.setMno(mno);
		String now = now();
		plan.setCreatedAt(now);
		plan.setUpdatedAt(now);
		planDao.insert(plan);
		Plan saved = planDao.findById(plan.getId());
		return new PlanSaveResult(saved, overlaps(saved));
	}

	public List<Plan> listByMember(int mno) {
		return planDao.findAllByMno(mno);
	}

	public Page<Plan> search(PlanSearchCondition condition, int requesterMno, boolean isAdmin, boolean includeAll) {
		if (!isAdmin || !includeAll) {
			condition.setMno(requesterMno);
		}
		int total = planDao.getTotalCount(condition);
		List<Plan> list = planDao.search(condition);
		return Page.of(condition, total, list);
	}

	public Plan get(long id, int requesterMno, boolean isAdmin) {
		Plan plan = planDao.findById(id);
		if (plan == null) throw notFound();
		verifyOwner(plan, requesterMno, isAdmin);
		return plan;
	}

	/** N:1 조인으로 계획과 작성자 정보를 함께 조회 */
	public Plan getDetail(long id, int requesterMno, boolean isAdmin) {
		Plan plan = planDao.findDetail(id);
		if (plan == null) throw notFound();
		verifyOwner(plan, requesterMno, isAdmin);
		return plan;
	}

	@Transactional
	public PlanSaveResult update(long id, int requesterMno, boolean isAdmin, PlanRequest req) {
		Plan current = get(id, requesterMno, isAdmin);
		memberDao.lockByMno(current.getMno());
		Plan plan = toPlan(req, new Plan());
		plan.setId(id);
		plan.setMno(current.getMno());
		plan.setVersion(req.version() != null ? req.version() : current.getVersion());
		plan.setUpdatedAt(now());
		if (planDao.update(plan) == 0) {
			throw new ApiException(HttpStatus.CONFLICT, "PLAN_CONFLICT",
					"다른 곳에서 이 계획이 먼저 수정되었습니다. 최신 내용을 확인한 뒤 다시 저장해 주세요.", planDao.findById(id));
		}
		Plan saved = planDao.findById(id);
		return new PlanSaveResult(saved, overlaps(saved));
	}

	@Transactional
	public void delete(long id, int requesterMno, boolean isAdmin) {
		Plan current = get(id, requesterMno, isAdmin);
		if (planDao.delete(current.getId()) == 0) throw notFound();
	}

	private List<Plan> overlaps(Plan p) {
		return planDao.findOverlaps(p.getMno(), p.getPlanDate(), p.getStartTime(), p.getEndTime(), p.getId());
	}

	private static void verifyOwner(Plan plan, int requesterMno, boolean isAdmin) {
		if (!isAdmin && (plan.getMno() == null || !plan.getMno().equals(requesterMno))) {
			throw new ApiException(HttpStatus.FORBIDDEN, "FORBIDDEN", "다른 사용자의 송금 계획에 접근할 수 없습니다.");
		}
	}

	private static Plan toPlan(PlanRequest r, Plan p) {
		if (r.endTime().compareTo(r.startTime()) <= 0) {
			throw new ApiException(HttpStatus.BAD_REQUEST, "BAD_REQUEST", "종료 시각은 시작 시각보다 늦어야 합니다.");
		}
		p.setTitle(r.title().strip());
		p.setSymbol(r.symbol().strip().toUpperCase());
		p.setDirection(r.direction());
		p.setAmountKrw(r.amountKrw());
		p.setPlanDate(r.planDate());
		p.setStartTime(r.startTime());
		p.setEndTime(r.endTime());
		p.setPremiumPct(r.premiumPct());
		p.setMemo(r.memo());
		return p;
	}

	private static ApiException notFound() {
		return new ApiException(HttpStatus.NOT_FOUND, "PLAN_NOT_FOUND", "그런 송금 계획이 없습니다.");
	}

	private static String now() {
		return LocalDateTime.now(KST).atZone(KST).withNano(0).format(TS);
	}
}
