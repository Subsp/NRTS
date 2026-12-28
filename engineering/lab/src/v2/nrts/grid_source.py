"""Native grid coordinates alongside, never instead of, literal source records."""

DRAWING="{http://schemas.openxmlformats.org/drawingml/2006/main}"
MAX_CELLS=20000
MAX_COLS=128


def describe_slides(slide,loc,records,issues):
    """Annotate actual drawing table cells. Do not infer cells from neighboring text boxes."""
    a=DRAWING
    for table_no,table in enumerate(slide.iter(a+"tbl"),1):
        where=dict(loc,table=table_no)
        lines=table.findall(a+"tr")
        width=len(table.findall(a+"tblGrid/"+a+"gridCol"))
        if (not 0<width<=MAX_COLS or not lines or len(lines)*width>MAX_CELLS
                or any(t is not table and t.tag==a+"tbl" for t in table.iter())
                or any(len(line.findall(a+"tc"))!=width for line in lines)):
            issues.append(("source.table_layout",[],where))
            continue
        # Keep every XML grid position, including an empty cell in the middle
        # of a row. Merge continuations cannot borrow a neighboring value.
        marked=[]
        related=[]
        problems=[]
        links=[]
        for line_no,line in enumerate(lines,1):
            for col,cell in enumerate(line.findall(a+"tc"),1):
                if (any(cell.get(k,"1")!="1" for k in ("rowSpan","gridSpan")) or
                    any(cell.get(k,"0") not in ("0","false") for k in ("hMerge","vMerge"))):
                    marked.append([line_no,col])
                paras=cell.findall(a+"txBody/"+a+"p")
                # The literal label of a hyperlink is readable. Its target is
                # external to the text and is never fetched or used as support.
                if any(n.tag in (a+"hlinkClick",a+"hlinkMouseOver") for n in cell.iter()):
                    links.append([line_no,col])
                if (not paras or len(cell.findall(a+"txBody"))!=1 or
                    len(list(cell.iter(a+"p")))!=len(paras) or
                    any(n.tag in (a+"fld",a+"blip") or not n.tag.startswith(a)
                        for n in cell.iter())):
                    problems.append([line_no,col])
                for part,para in enumerate(paras,1):
                    row=records.get(para)
                    if row is None:
                        continue
                    row["cell"]=dict(table=table_no,row=line_no,column=col,part=part)
                    related.append(row)
        if not related:
            issues.append(("source.table_unread",[],where))
            continue
        related[0]["grid"]=dict(rows=len(lines),columns=width,merged=marked,partial=problems,link=links)
        if problems:
            issues.append(("source.cell_partial",[],dict(where,count=len(problems))))
