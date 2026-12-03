"""Stable categories for the review archive. Display strings remain plain JSON strings."""
class ReviewIssues(list):
    def __init__(self):
        super().__init__()
        self.codes=set()
        self.conflict=False

    def add(self,code,message,conflict=False):
        self.append(message)
        self.codes.add(code)
        self.conflict |= conflict

    def extend(self,other):
        super().extend(other)
        if isinstance(other,ReviewIssues):
            self.codes.update(other.codes)
            self.conflict |= other.conflict

    def fields(self):
        return {"issues":list(self),"issueCode":"+".join(sorted(self.codes)),"category":"conflict" if self.conflict else "unresolved"}


class DiagnosticError(ValueError):
    def __init__(self,code,text,category="unresolved"):
        super().__init__(text)
        self.code=code
        self.category=category


def note(code,message,subject=None,category="unresolved"):
    record={"issueCode":code,"category":category,"reason":message,"evidence":[]}
    if subject is not None:record["subject"]=subject
    return record


def note_fields(error,default):
    return {"issueCode":getattr(error,"code",default),"category":getattr(error,"category","unresolved")}

