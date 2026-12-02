import os
import pythoncom
import win32com.client
import win32print
import pywintypes

SAFE_PRINTER = "Microsoft Print to PDF"


def _get_safe_local_printer() -> str | None:
    try:
        printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL)
        names = [p[2] for p in printers]
        if SAFE_PRINTER in names:
            return SAFE_PRINTER
    except Exception:
        pass
    return None


def pptx_to_pdf(input_path: str, output_path: str) -> str:
    abs_in = os.path.abspath(input_path)
    abs_out = os.path.abspath(output_path)

    original_printer = None
    switched_printer = False
    safe_printer = _get_safe_local_printer()

    if safe_printer:
        try:
            original_printer = win32print.GetDefaultPrinter()
            if original_printer != safe_printer:
                win32print.SetDefaultPrinter(safe_printer)
                switched_printer = True
        except Exception:
            pass

    pythoncom.CoInitialize()
    powerpoint = None
    presentation = None
    try:
        try:
            powerpoint = win32com.client.DispatchEx("PowerPoint.Application")
            powerpoint.DisplayAlerts = 1  # ppAlertsNone
        except pywintypes.com_error as exc:
            raise RuntimeError(
                "Microsoft PowerPoint não encontrado neste computador. "
                "Ele é necessário para converter arquivos PPTX em PDF."
            ) from exc

        presentation = powerpoint.Presentations.Open(
            abs_in, ReadOnly=True, Untitled=False, WithWindow=False
        )
        presentation.SaveAs(abs_out, 32)  # 32 = ppSaveAsPDF
        return abs_out
    except RuntimeError:
        raise
    except pywintypes.com_error as exc:
        raise RuntimeError(
            "Não foi possível converter o PPTX pelo PowerPoint. "
            "Verifique se o arquivo não está corrompido ou protegido por senha."
        ) from exc
    finally:
        if presentation is not None:
            try:
                presentation.Close()
            except Exception:
                pass
        if powerpoint is not None:
            try:
                if powerpoint.Presentations.Count == 0:
                    powerpoint.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()

        if switched_printer and original_printer:
            try:
                win32print.SetDefaultPrinter(original_printer)
            except Exception:
                pass