from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.utils.dateparse import parse_date
from django.views.generic import TemplateView

from ai_agent.domain.repository.observations import ObservationRepository
from ai_agent.domain.service.observation import ObservationService
from ai_agent.domain.tools.skill_chain_game.skill_tools import SkillToolCatalog

DD_TOOL_DESCRIPTIONS = {
    "administrative_sanctions": "行政処分の公表情報を調査します。",
    "corporate_identity": "法人番号などから法人の実在性を調査します。",
    "news_and_reputation": "報道・企業発表や口コミを調査します。",
    "official_information": "企業公式サイトの事業情報を調査します。",
}


class EvaluationView(TemplateView):
    """管理者にToolの使用状況を表示する。"""

    template_name = "ai_agent/evaluation.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        """不正な日付を無視して全期間を表示せず、入力エラーを返す。"""
        try:
            dates = [
                parse_date(request.GET[name]) if request.GET.get(name) else None
                for name in ("start", "end")
            ]
            if any(
                request.GET.get(name) and value is None
                for name, value in zip(("start", "end"), dates)
            ):
                raise ValueError
            if dates[0] and dates[1] and dates[0] > dates[1]:
                raise ValueError
        except ValueError:
            return HttpResponseBadRequest("日付または期間が不正です。")
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        domain = self.request.GET.get("domain", "game")
        if domain not in {"game", "due_diligence"}:
            domain = "game"
        start_text = self.request.GET.get("start", "")
        end_text = self.request.GET.get("end", "")
        start = parse_date(start_text) if start_text else None
        end = parse_date(end_text) if end_text else None
        status = self.request.GET.get("status", "")
        records = ObservationRepository.list(domain, start, end, status)
        descriptions = (
            DD_TOOL_DESCRIPTIONS
            if domain == "due_diligence"
            else {
                tool.name: tool.description for tool in SkillToolCatalog.definitions()
            }
        )
        rows = ObservationService.summarize(records)
        for row in rows:
            row["description"] = descriptions.get(row["name"], "")
        paginator = Paginator(records, 10)
        page_number = self.request.GET.get("page")
        requested_run = self.request.GET.get("run")
        if not page_number and requested_run:
            for index, record in enumerate(records):
                if record.run_id == requested_run:
                    page_number = index // paginator.per_page + 1
                    break
        page = paginator.get_page(page_number)
        recent_records = []
        for record in page:
            recent_records.append(
                {
                    "record": record,
                    "calls": sorted(
                        record.calls or [], key=lambda call: call.get("sequence", 0)
                    ),
                    "sources": (
                        ObservationService.sources([record])[0]
                        if domain == "due_diligence"
                        else []
                    ),
                }
            )
        _, cited_topics, topics = (
            ObservationService.sources(records)
            if domain == "due_diligence"
            else ([], 0, 0)
        )
        context.update(
            domain=domain,
            start=start_text,
            end=end_text,
            status=status,
            records=records,
            recent_records=recent_records,
            page=page,
            rows=rows,
            first_observed_at=ObservationRepository.first_observed_at(domain),
            chains=ObservationService.chains(records),
            cited_topics=cited_topics,
            topics=topics,
            coverage=round(100 * cited_topics / topics, 1) if topics else None,
        )
        return context
