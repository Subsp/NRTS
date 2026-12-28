"""Language-only observations, isolated from editing and from acceptance scoring."""
import re
import time

# Save only with an explicit diary request. A plain complaint can change the
# presentation but never consents to storing text, editing, or passing a test.
EXPLICIT=re.compile(r"^(?:(?:请|帮我|请帮我|麻烦|替我|把它)?(?:记录(?:一下)?(?:反馈|这次体验)|记下(?:这条)?反馈|反馈一下|我要反馈|我的反馈|我想反馈|反馈(?=[，, ：:])))")
SAVE=re.compile(r"(?:(?:请|麻烦|帮我|替我|请帮我|就))*"
                r"(?:把)?(?:刚才|刚刚|上面|上一句|这条|这次|这句|这个)?(?:的)?(?:反馈|意见|感受|体验)?"
                r"(?:记下|记下来|记录一下|记录下来|记录|保存为反馈)"
                r"(?:刚才的|这条|这个|我的|一下)?(?:意见|反馈|体验|感受)?(?:吧)?[。！!]?")
UNSURE=re.compile(r"[?？]|是否|能不能|可不可以|不确定|不知道|没试过|好不好|没想好|怎么记录|怀疑|也许|可能|假设|如果|例如|举例|原文|转述")
LANGUAGE=re.compile(r"按钮|输入框|自然语言|操作方式|要点击|按键|不用点|还得点|必须点|学会点|对话|打字|聊天|说话|只靠说|光说|只用说")
DENSITY=re.compile(r"信息量|信息太|图太|图上|图面|这张图|一次显示|显示太|内容太|看不懂|太多|太挤|太乱|太密|分层|分组|屏幕|一屏|首屏")
SUBJECT=re.compile(r"^(?:(?:我|我觉得|我感觉|我认为|我还是觉得|这个|这次|这条|这里|刚才|刚刚|这一项|刚才这条|上一步|用起来|这一步|操作|有点|特别|很|有些|还是|确实|真的|的|，|,|\s)+)")
COST=re.compile(r"费劲|费力|费事|费时间|费脑|难懂|看不明白|太多|不方便|看不懂|没看懂|很难|复杂|难用|太乱|很乱|太密|太挤|太繁琐|麻烦|不直观|太长|记不住|[还又]得点|还要点|需要学习|必须点|不得不点|必须学|没法只靠|不能只靠")
FAIL=re.compile(r"不通过|不对|错误|错了|不能用|不正确|不满意|不符合|有误|不准确|没通过|不合理|不合格|不接受|有问题|没对上|不够用|未通过")
STOP=re.compile(r"中断|没完成|没能完成|放弃了|无法继续|做不下去|没做完|卡住|无法完成")
OK=re.compile(r"符合预期|正确|满意|通过|很直观|很方便|轻松|看得懂|刚刚好|刚好|一目了然|适中|很清楚|很顺手|很顺畅|很合适|看明白了|顺利完成")
NAMES={"costly":"操作费力","interrupted":"没能完成","incorrect":"结果有误","correct":"符合预期"}


def classify(text,task):
    """Only unambiguous self-reports. In particular, don't match 通过 in 没通过."""
    if not text or UNSURE.search(text):
        return None
    if re.search(r"不是(?:不通过|不对|很?费劲|错误|不正确|不满意)|没(?:有)?(?:问题|错误)|并非|不一定|不算|不(?:费力|复杂|费劲|麻烦|难用)",text):
        return None
    language,density=bool(LANGUAGE.search(text)),bool(DENSITY.search(text))
    if language and density and re.search(r"[，,。；;]|但是|可是|然而",text):
        return None
    task="K2" if language else "K1" if density else task
    if FAIL.search(text):
        outcome="incorrect"
    elif STOP.search(text):
        outcome="interrupted"
    elif COST.search(text):
        outcome="costly"
    elif OK.search(text) and not re.search("不|没|无|哪|未|还要|不过|难|但|差|吗|太少|过少|失望|问题",text):
        outcome="correct"
    else:
        return None
    return task,outcome


def save(d,observation):
    if not d.trial or not d.lib:
        return d.say("收到这次反馈。本次会话没有启用本地反馈记录。")
    task,outcome=observation
    d.trial.record_dialogue(d.w,d.lib,d.key,elapsed=min(604800000,int((time.monotonic()-d.started)*1000)),
                            turns=d.turns,approvals=d.approvals,base=d.began,end=d.rev,task=task,outcome=outcome)
    topic={"K1":"画面信息量","K2":"对话操作"}.get(task,"刚才的任务")
    return d.say(f"已在本机记录{topic}的反馈（{NAMES[outcome]}）。没有保存原话，也不会自动判定验收通过。"
                 +("工程提议仍在预览。" if d.pending else ""))


def turn(d,text):
    """Runs before every controller, including a proposal with its own confirmation grammar."""
    last,d.observation=d.observation,None
    prefix=EXPLICIT.match(text)
    if last and SAVE.fullmatch(text):
        return save(d,last)
    if prefix:
        note=classify(text[prefix.end():].lstrip("，, ：:"),d.task)
        if note:
            return save(d,note)
        return d.say("这句话没有记入反馈。可以直接说一件事，比如哪一步费力，或哪里不符合预期。")
    if last and re.fullmatch(r"(?:好|好的|行|是|可以|同意|确认|没问题|批准|执行吧|就这样|对|没错|是的)[！!。]?",text):
        d.observation=last
        return d.say("还没有记录反馈，也没有执行工程修改。想记录刚才的感受，可以说“记下来”。")
    if last and re.fullmatch(r"(?:不用|先别|不要|别|不必|不|暂时不|取消)(?:再)?(?:保存|记录|记|记下)(?:了|反馈|这条反馈)?[！!。]?",text):
        return d.say("已放弃这条反馈。工程没有改动。")
    if not last and SAVE.fullmatch(text) and re.search("反馈|意见|记下来|感受",text):
        return d.say("没有可直接记录的上一条反馈。告诉我哪里不对或费力就行。")
    if len(text)>92 or not (SUBJECT.match(text) or DENSITY.search(text) or LANGUAGE.search(text)):
        return
    if (UNSURE.search(text) or re.search(
            r"帮我|请|我要|只讲|只看|精简|展开|返回|重做|换|怎么|取消|修改|确认|改成|追踪|查看|以后|改为|记下|记录|不要|再显示|讲讲|简单点",text)):
        return
    note=classify(text,d.task)
    # A compliment alone, like accepting a change, is never evidence of user success.
    if not note or note[1]=="correct":
        return
    d.observation=note
    paged_review=(d.view.get("deltaReview",{}).get("mode") in ("cases","records","effects")
                  or d.view.get("renewal",{}).get("mode")=="cases")
    if (note==("K1","costly") and not ((d.pending and not paged_review) or d.scan or d.waiting or d.job or d.choice) and
            re.search("信息太多|太乱|太挤|看不懂|图太密|太复杂",text)):
        return  # Let the ordinary information-density handler simplify the view.
    aid=("你可以直接说目标，不用记按钮。"
         if note[0]=="K2" else "可以告诉我只保留哪一部分。" if note[0]=="K1" else
         "我可以回查这次判断的依据。" if note[1]=="incorrect" else "告诉我想达到的结果，我来拆步骤。")
    return d.say(aid+("提议仍在预览。" if d.pending else "")+
                 ("这条反馈还没保存。想留在本机可以说“记下来”。" if d.trial else "本次会话不保存反馈。"))
