package com.ssafy.kimpplanner.model.dao;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanSearchCondition;
import com.ssafy.kimpplanner.model.dto.SearchCondition;

@SpringBootTest
@Transactional
class MyBatisDaoTest {

	@Autowired
	private MemberDao memberDao;

	@Autowired
	private PlanDao planDao;

	@Test
	void memberAndPlanAssociationsDynamicSearchAndOptimisticLock() {
		Member member = Member.builder()
				.name("김프테스터")
				.email("mybatis-test@ssafy.com")
				.password("{noop}1234")
				.role("USER")
				.createdAt("2026-11-24T17:00:00+09:00")
				.build();
		assertThat(memberDao.insert(member)).isEqualTo(1);
		assertThat(member.getMno()).isNotNull();

		Plan p1 = Plan.builder()
				.mno(member.getMno())
				.title("XRP 해외 송금")
				.symbol("XRP")
				.direction("to_foreign")
				.amountKrw(3_000_000L)
				.planDate("2030-05-01")
				.startTime("14:00")
				.endTime("16:00")
				.premiumPct(1.25)
				.memo("수수료 저렴")
				.createdAt("2026-11-24T17:00:00+09:00")
				.updatedAt("2026-11-24T17:00:00+09:00")
				.build();
		Plan p2 = Plan.builder()
				.mno(member.getMno())
				.title("TRX 국내 송금")
				.symbol("TRX")
				.direction("to_domestic")
				.amountKrw(2_000_000L)
				.planDate("2030-05-01")
				.startTime("15:00")
				.endTime("17:00")
				.premiumPct(2.10)
				.memo("시간 겹침 테스트")
				.createdAt("2026-11-24T17:00:00+09:00")
				.updatedAt("2026-11-24T17:00:00+09:00")
				.build();
		planDao.insert(p1);
		planDao.insert(p2);

		// 1:N collection JOIN
		Member detail = memberDao.selectDetail("mybatis-test@ssafy.com");
		assertThat(detail).isNotNull();
		assertThat(detail.getPlans()).hasSize(2);

		// N:1 association JOIN
		Plan planDetail = planDao.findDetail(p1.getId());
		assertThat(planDetail.getMember()).isNotNull();
		assertThat(planDetail.getMember().getEmail()).isEqualTo("mybatis-test@ssafy.com");

		// 겹침 조회 (p1 14:00~16:00 vs p2 15:00~17:00)
		List<Plan> overlaps = planDao.findOverlaps(member.getMno(), "2030-05-01", "14:00", "16:00", p1.getId());
		assertThat(overlaps).extracting(Plan::getId).containsExactly(p2.getId());

		// 동적 쿼리 (symbols foreach + keyword + pagination)
		PlanSearchCondition cond = new PlanSearchCondition();
		cond.setMno(member.getMno());
		cond.setSymbols(List.of("XRP", "SOL"));
		cond.setKeyword("해외");
		assertThat(planDao.getTotalCount(cond)).isEqualTo(1);
		assertThat(planDao.search(cond)).extracting(Plan::getSymbol).containsExactly("XRP");

		// 낙관적 잠금 (version=0 성공 -> version=1, stale version=0 실패)
		Plan loaded = planDao.findById(p1.getId());
		loaded.setTitle("XRP 수정됨");
		assertThat(planDao.update(loaded)).isEqualTo(1);
		assertThat(planDao.update(loaded)).isEqualTo(0);

		// 회원 검색 페이징
		SearchCondition mc = new SearchCondition("email", "mybatis-test", 1);
		assertThat(memberDao.getTotalCount(mc)).isEqualTo(1);
		assertThat(memberDao.search(mc)).hasSize(1);
	}
}
