import asyncio
import json

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import render
from django.views import View

from ai_agent.domain.repository.observations import ObservationRepository
from ai_agent.domain.service.due_diligence import DueDiligenceService


class DueDiligenceForm(forms.Form):
    company = forms.CharField(label="企業名", max_length=100, strip=True)
    location = forms.CharField(label="所在地", max_length=100, strip=True)
    purpose = forms.CharField(label="調査目的・調査項目", max_length=100, strip=True)


class DueDiligenceView(View):
    def get(self, request, run_id=None):
        if run_id:
            if not request.user.is_superuser:
                raise PermissionDenied
            record = ObservationRepository.get_dd(run_id)
            if record is None:
                raise Http404
            findings = []
            for topic in DueDiligenceService.TOPICS:
                findings.append(
                    {
                        "topic": topic,
                        "sources": [
                            source
                            for source in record.evidence
                            if source.get("topic") == topic
                            and source.get("kind") in {"search", "citation"}
                        ],
                    }
                )
            return render(
                request,
                "ai_agent/dd_result.html",
                {"record": record, "findings": findings},
            )
        return render(request, "ai_agent/dd.html", {"form": DueDiligenceForm()})

    def post(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied
        form = DueDiligenceForm(request.POST)
        if not form.is_valid():
            return render(request, "ai_agent/dd.html", {"form": form}, status=400)

        def events():
            loop = asyncio.new_event_loop()
            iterator = DueDiligenceService().stream(**form.cleaned_data)
            run_id = None
            try:
                while True:
                    try:
                        event = loop.run_until_complete(anext(iterator))
                    except StopAsyncIteration:
                        break
                    if event["type"] == "run.started":
                        run_id = event["run_id"]
                    # Tool output and arguments may contain private or unsafe URLs.
                    payload = {
                        key: event[key]
                        for key in ("type", "run_id", "tool_name", "status")
                        if key in event
                    }
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            finally:
                try:
                    loop.run_until_complete(iterator.aclose())
                finally:
                    loop.close()
                    if run_id:
                        ObservationRepository.interrupt(run_id)

        response = StreamingHttpResponse(
            events(), content_type="text/event-stream; charset=utf-8"
        )
        response["Cache-Control"] = "no-store"
        response["X-Accel-Buffering"] = "no"
        return response
