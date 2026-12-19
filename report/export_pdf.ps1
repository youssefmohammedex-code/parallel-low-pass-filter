# Opens the report in Microsoft Word (hidden), fills in the table of contents and the lists of
# figures and tables, saves the .docx and saves a PDF next to it.
#
#   powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1                 # report/REPORT.pdf
#   powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1 -Docx <file.docx>
param([string]$Docx = (Join-Path $PSScriptRoot 'REPORT.docx'))
$ErrorActionPreference = 'Stop'
$docx = [string](Resolve-Path $Docx)
$pdf  = [string]([IO.Path]::ChangeExtension($docx, '.pdf'))
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($docx, $false, $false)
    # Otherwise Word writes the Office user's name into the file's "last modified by" field.
    $doc.RemovePersonalInformation = $true
    # Tighter contents lines, so the contents and the lists each fit on one page (-20, -21 = TOC 1, TOC 2).
    foreach ($id in -20, -21) { $doc.Styles.Item($id).ParagraphFormat.SpaceAfter = 2 }
    # Twice: the first pass inserts the lists (which moves pages), the second fixes their page numbers.
    for ($i = 0; $i -lt 2; $i++) {
        [void]$doc.Fields.Update()
        for ($j = 1; $j -le $doc.TablesOfContents.Count; $j++) { $doc.TablesOfContents.Item($j).Update() }
    }
    $doc.Save()
    $doc.SaveAs2([ref]$pdf, [ref]17)   # 17 = PDF
    "Pages: " + $doc.ComputeStatistics(2)
    $doc.Close([ref]0)
    "Wrote $pdf"
} finally {
    $word.Quit()
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
