"""Read-only, version-scoped tools for source schedules and state traces."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ...kernel import Problem, require
from .contract import Offset, STRICT, result, tool

PathName = Annotated[str, Field(min_length=1, max_length=512)]
Search = Annotated[str, Field(max_length=640)]


class Reading(BaseModel):
    model_config = STRICT
    metric: Literal['entries','final','first_entry','events','transitions','steps','consumed']
    target: PathName | None = None


class Exercises:
    def _exercise_scope(self):
        return self.d, self.actor, self.p, self.b, self.r

    @tool
    def schedules(self, section: Literal['checks','missing','rows','study']='checks',
                  query: Search='', offset: Offset=0):
        """核对本版登记表与生成模型。checks 查直接接口及左右来源行，missing 查未配对，rows 查表格字段、行与模型位置。
        study 查机械、光学、电气、流体、软件和热学的两端登记值与补充复算。direct 为已列直接判据，不能重复累计。
        query 可筛参数名、接线编号、端点、限定名或资料名。用 next 翻页。paired=false 时不能用表格证明模型内容。"""
        from ..registers import review
        from .investigation import bounded,fields,matches
        try:
            record=review(*self._exercise_scope())
        except ValueError as exc:
            raise Problem('model.schedule','could not rebuild schedules') from exc
        s=record['summary']
        rows=[]
        for item in (record['study']['rows'] if section=='study' else s[section]):
            if section=='rows':
                row=fields(item,'file row kind key modelLine label value unit id sourceKey targetKey')
                row.update(fields(item.get('fields',{}),'object_id terminal connection_id from_id from_port to_id to_port'))
            elif section=='study':
                row=fields(item,'connection domain label status reason formula direct leftSource rightSource connectionSource')
            elif section=='checks':
                row=fields(item,'label key op other connection left right unit status leftSource rightSource')
            else:
                row=fields(item,'key connection reason source')
            if matches(query,row,' '.join(row)):rows.append(row)
        rows.sort(key=lambda row:row.get('status')=='holds')
        return result(dict(bounded(rows,20,offset,8300),basis='register_sources',section=section,
                           scopeCounts=record['study']['counts'] if section=='study' else None,
                           manualInputs=[fields(t,'file connection original') for t in record['additions']],
                           paired=record['paired'],counts=s['counts'],context=fields(s['context'],
                           'system revision configuration condition basis'),physicalSignoff=False))

    @tool
    def machines(self, query: Search='', offset: Offset=0):
        """找可回放状态机、事件、可观测需求及字段。按状态机名筛选。用 trial 回放，不能用目录推断运行结果。"""
        from ..replay import catalog
        from .investigation import bounded,fields,matches
        if self._catalog is None:
            self._catalog=catalog(*self._exercise_scope())
        data=self._catalog
        rows=[]
        for m in data['machines']:
            if not matches(query,m,'machine definition'):continue
            row=fields(m,'machine definition file line initial')
            row.update(states=m['states'][:18],events=m['events'][:20],
                       edges=[fields(t,'path event guard enabled source target line') for t in m['transitions'][:14]],
                       requirements=[fields(r,'requirement fields types file line') for r in m['requirements'][:6]],
                       detailsLimited=(len(m['states'])>18 or len(m['events'])>20 or len(m['transitions'])>14
                                       or len(m['requirements'])>6 or bool(m['omittedRequirements'])))
            rows.append(row)
        return result(dict(bounded(rows,5,offset,9000),basis='machine_catalog',available=data['available'],
                           unsupported=len(data['unsupported']),reason=data['reason'][:260],physicalSignoff=False))

    @tool
    def trial(self, machine: PathName, events: Annotated[list[PathName],Field(max_length=128)],
              maxSteps: Annotated[int,Field(ge=1,le=256)]=64,
              pathBudget: Annotated[int,Field(ge=0,le=256)]=0,
              requirement: PathName | None=None,
              bindings: Annotated[dict[str,Reading],Field(max_length=16)] | None=None, offset: Offset=0):
        """只读回放当前版，先查 machines。输入完整限定名。可选 requirement 与 bindings 一起给出。
        bindings 的键为需求字段名，值含 metric 和 target。events 统计指定事件次数，entries 统计进入状态次数，
        final 检查结束状态，first_entry 查首次进入，transitions 统计指定迁移。steps 和 consumed 不填 target。
        pathBudget 只探索固定守卫下的可达性。观测绑定须注明选择依据，不代表实物。"""
        from ..replay import run
        from .investigation import bounded,fields
        require(bool(requirement)==bool(bindings),'model.binding','need requirement and bindings together')
        request=dict(machine=machine,events=events,maxSteps=maxSteps,pathBudget=pathBudget)
        if requirement:
            request.update(requirement=requirement,
                           bindings={k:v.model_dump(exclude_none=True) for k,v in bindings.items()})
        try:
            x=run(*self._exercise_scope(),request)
        except ValueError as exc:
            raise Problem('model.trial','confirm machine, event, requirement and binding') from exc
        actual=fields(x['coverage'],'statesVisited transitionsTaken')
        trace=[fields(t,'path event guard enabled source target file line') for t in x['trace']]
        survey=x.get('pathSurvey')
        exploration=None
        if survey:
            exploration=fields(survey,'pending reachabilityComplete statesVisited transitionsTaken policy')
            if survey['reachabilityComplete']:
                exploration.update(unreachable=survey['unreachable'][:10],partial=len(survey['unreachable'])>10)
        trial=fields(x.get('traceCheck') or {},'requirement status observations basis physicalApplicability file')
        fault=fields(x.get('fault') or {},'status reason state event file line')
        return result(dict(bounded(trace,20,offset,3400),basis='state_trace',trial=request,actual=actual,
                           observation=trial or None,exploration=exploration,fault=fault or None,
                           physicalSignoff=False,saved=False,**fields(x,'initial current status consumed traceHash')))

