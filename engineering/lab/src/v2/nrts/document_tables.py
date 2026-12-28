"""Read-only, version-pinned table windows. No promotion, matching by title or inferred headings."""
from collections import defaultdict
from dataclasses import dataclass, field

from . import documents, refresh, registers, sources
from .board_view import _head
from .grid_source import MAX_COLS
from .kernel import require
from .store import row_count

TEXT_GRID=(".pptx",".docx",".md")
SHEETS=(".csv",".xlsx")
FORMATS=TEXT_GRID+SHEETS
MAX_GRIDS=512
MAX_RECORDS=50000


@dataclass
class Grid:
    locator: dict
    rows: int
    columns: int
    heading: bool=False
    warnings: set=field(default_factory=set)
    cells: dict=field(default_factory=dict)
    flags: dict=field(default_factory=dict)
    rows_with_records: set=field(default_factory=set)
    indices: dict=field(default_factory=dict)

    def add(self,row,column,text,index,locator,part=1):
        require(1<=row<=self.rows and 1<=column<=self.columns,"source.locator","outside the grid")
        self.rows_with_records.add(row)
        if index is not None:
            self.indices[index]=row
        if text:
            self.cells.setdefault((row,column),[]).append((text,index,locator,part))

    def summary(self):
        return dict(locator=self.locator,rows=self.rows,columns=self.columns,explicitHeader=self.heading,
                    warnings=sorted(self.warnings),flaggedCells=len(self.flags))

    def read(self,row,column,limit=96):
        require(type(row) is int and type(column) is int and 1<=row<=self.rows and 1<=column<=self.columns,
                "table.position","row or column outside the selected table")
        point=(row,column)
        refs=self.cells.get(point,[])
        # Paragraphs stay distinct; an empty or merged cell does not inherit content.
        text="\n".join(t[0] for t in refs)
        status=self.flags.get(point,"text" if text else "unread" if "partial" in self.warnings
                              and row not in self.rows_with_records else "empty")
        return dict(row=row,column=column,text=text[:limit],truncated=len(text)>limit,
                    status=status,parts=len(refs),citations=[dict(index=i,locator=loc,part=n)
                    for _,i,loc,n in refs[:4]])

    def part(self,row,column,part):
        cell=self.read(row,column)
        require(type(part) is int and 1<=part<=cell["parts"],"table.part","no such nonempty paragraph")
        return self.cells[(row,column)][part-1]

    def headings(self):
        """Only use a heading if the register reader bound it explicitly."""
        if not self.heading:
            return {}
        return {i:self.cells[1,i][0][0].strip() for i in range(1,self.columns+1)
                if len(self.cells.get((1,i),[]))==1 and (1,i) not in self.flags}

    def row_label(self):
        """Give a lateral window context from the original column, never a global identity."""
        from .schedule import ALIASES
        columns=self.headings()
        for role in ("name","ref","object_id","connection_id","property"):
            matched=[i for i,title in columns.items()
                     if ALIASES.get(title.casefold(),title.casefold())==role]
            if len(matched)==1 and any(c==matched[0] and r>1 for r,c in self.cells):
                return matched[0]

    def window(self,row,column,height,width):
        require(all(type(n) is int for n in (row,column,height,width)) and
                1<=row<=self.rows and 1<=column<=self.columns and 1<=height<=6 and 1<=width<=5,
                "table.position","one-based cell window, at most six rows by five columns")
        return dict(self.summary(),row=row,column=column,
                    values=[[self.read(r,c) for c in range(column,min(column+width,self.columns+1))]
                            for r in range(row,min(row+height,self.rows+1))])


def _slides(rows):
    groups=defaultdict(list)
    for i,record in enumerate(rows):
        if cell:=record.get("cell"):
            loc=record["locator"]
            groups[loc["page"],loc["member"],cell["table"]].append((i,record))
    for (page,member,number),group in groups.items():
        info=group[0][1].get("grid")
        require(info and all("grid" not in r for _,r in group[1:]),"source.locator","table bounds")
        hidden=group[0][1]["locator"]["hidden"]
        grid=Grid(dict(page=page,member=member,table=number,hidden=hidden),info["rows"],info["columns"])
        if hidden:
            grid.warnings.add("hidden")
        for kind in ("link","merged","partial"):
            for point in info.get(kind,[]):
                grid.flags[tuple(point)]=kind
                grid.warnings.add(kind)
        for i,record in group:
            cell=record["cell"]
            loc=record["locator"]
            require(loc["hidden"]==hidden,"source.locator","hidden slide")
            grid.add(cell["row"],cell["column"],record["text"],i,loc,cell["part"])
        yield grid


def _text(rows,ext,issues):
    for indices,reason in registers.candidates(rows,ext):
        first=rows[indices[0]]
        loc=first["locator"]
        width=len(registers.cells(first,ext))
        if ext==".md":
            # The first physical line pins the table. The delimiter line is not
            # a data row; each displayed row keeps its own physical line number.
            place=dict(table=loc["line"],line=loc["line"])
            count=len(indices)
        else:
            place={k:loc[k] for k in ("member","section","block","table")}
            count=first.get("grid",{}).get("rows",rows[indices[-1]]["locator"]["row"])
        require(0<width<=MAX_COLS and 0<count<=MAX_RECORDS,"table.size","document grid dimensions")
        grid=Grid(place,count,width)
        if reason:
            grid.warnings.add(reason)
        if ext==".docx" and any(e.get("table")==loc["table"] for e in issues):
            grid.warnings.add("partial")
        if ext==".md" and reason in ("layout","markup"):
            # Escaped pipes or inline markup can change the order. Do not label
            # the fragments as physical cells even if some lines look regular.
            grid.warnings.add("unavailable")
            yield grid
            continue
        for n,i in enumerate(indices,1):
            rec=rows[i]
            line=rec["locator"].get("row",n)
            if rec.get("headingIndex")==indices[0]:
                grid.heading=True
            for col,value in enumerate(registers.cells(rec,ext),1):
                grid.add(line,col,value,i,rec["locator"])
        yield grid


def _sheets(data,ext,rows):
    # A spreadsheet snapshot can contain canonicalized keys. Source order must
    # come from the authorized workbook, never the order of the serialized keys.
    indexes={(r["locator"]["sheet"],r["locator"]["row"]):i for i,r in enumerate(rows)}
    for n,(name,lines) in enumerate(sources.tabular(data,ext),1):
        width=max((len(line) for line in lines),default=0)
        if not width:
            continue
        require(width<=MAX_COLS and len(lines)<=MAX_RECORDS,"table.size","sheet dimensions")
        grid=Grid(dict(sheet=name,table=n),len(lines),width,True)
        if ext==".xlsx":
            grid.warnings.add("values_only")
        for row,line in enumerate(lines,1):
            index=indexes.get((name,row))
            for col,value in enumerate(line,1):
                grid.add(row,col,value,index,dict(sheet=name,row=row))
                if value.startswith("="):
                    grid.flags[row,col]="formula"
                    grid.warnings.add("formula")
        yield grid


def load(w,state,doc,sha,*,lib=None,key=None):
    """Reparse when a library is available. A protocol-only caller only gets the fixed snapshot."""
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    b=state["bindings"].get(doc)
    require(b and b.get("snapshot") and b["sha256"]==sha,"source.stale",doc)
    ext=b["ext"]
    require(ext in FORMATS and (lib is not None or ext in TEXT_GRID),"table.format","source table unavailable")
    descriptor=state["sources"][doc]
    require(row_count(descriptor)<=MAX_RECORDS,"table.size",doc)
    rows=list(w.source_rows(descriptor))
    if lib is not None:
        require(lib.workspace(key).path==w.path,"investigation.scope","wrong project")
        _,data=refresh.read(lib,key,state,doc)
        actual=documents.slides(data)[3] if ext==".pptx" else registers.replay(data,ext,doc)
        if actual!=rows:
            # Purely additive grid coordinates can be recovered on read from an
            # older literal snapshot. No older source is promoted to a register.
            require(ext in TEXT_GRID and len(actual)==len(rows) and
                    all(set(old)=={"text","locator"} and
                        old["text"]==new["text"] and old["locator"]==new["locator"]
                        for old,new in zip(rows,actual)),
                    "source.locator","source records differ")
            rows=[{k:v for k,v in record.items() if k in ("text","locator","grid","cell")} for record in actual]
    if ext==".pptx":
        iterator=_slides(rows)
    elif ext in SHEETS:
        iterator=_sheets(data,ext,rows)
    else:
        issues=[i["detail"] for i in state.get("issues",{}).values()
                if i["source"]==doc and i["kind"].startswith("source.") and isinstance(i.get("detail"),dict)]
        iterator=_text(rows,ext,issues)
    tables=[]
    for grid in iterator:
        require(len(tables)<MAX_GRIDS,"table.size",doc)
        tables.append(grid)
    return tables


def pick(grids,table,page=0):
    require(type(table) is int and type(page) is int and table>0 and page>=0,"table.position","table and page")
    exact=[g for g in grids if g.locator["table"]==table and g.locator.get("page",0)==page]
    require(len(exact)==1,"table.unknown","one exact page and table required")
    return exact[0]


def snapshot(w,base,source,sha256,*,offset=0,limit=10,table=None,page=0,row=1,column=1,height=4,width=4):
    revision,state=w.read()
    require(type(base) is int and revision==base,"edit.conflict",revision)
    grids=load(w,state,source,sha256)
    result=dict(revision=base,source=source,sha256=sha256,scope="snapshot_only",total=len(grids))
    if table is not None:
        grid=pick(grids,table,page)
        require("unavailable" not in grid.warnings,"table.layout","cannot recover exact cells")
        result["window"]=grid.window(row,column,height,width)
    else:
        require(type(offset) is int and type(limit) is int and 0<=offset and 1<=limit<=40,"table.position","offset")
        result.update(offset=offset,tables=[g.summary() for g in grids[offset:offset+limit]])
    _head(w,base)
    return result
