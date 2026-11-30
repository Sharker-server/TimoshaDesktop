; Установщик Тимоши (Inno Setup 6). Собирается из «Собрать TimoshaDesktop.bat».
; Полная версия:  ISCC timosha.iss        Lite:  ISCC /DLITE timosha.iss
;
; 2.4:
;  • ставится в Program Files (нужны права администратора, Windows спросит один раз);
;  • программа лежит папкой (PyInstaller onedir) — так быстрее запускается и реже пугает антивирусы;
;  • если Тимоша уже стоит — экран «Обновить / Восстановить / Удалить»;
;    если стоит более новая версия — предупреждаем;
;  • перед копированием закрываем запущенного Тимошу;
;  • старую установку «только для меня» (2.3 и раньше, в AppData\Local\Programs) убираем сами,
;    настройки и автозапуск при этом сохраняются;
;  • при удалении спрашиваем, стереть ли настройки, напоминалки и память.
; Настройки и память всегда живут у пользователя: реестр HKCU\Software\<AppKey> и папка %APPDATA%\<AppKey>.
#define AppVersion "2.28.1"
#ifdef LITE
  #define AppName "Timosha Desktop Lite"
  #define OldName "TimoshaDesktop Lite"
  #define ExeName "TimoshaDesktop-Lite.exe"
  #define AppKey "TimoshaDesktop-Lite"
  #define AppGuid "{{8E6C2B43-5D7A-4C1E-9F2B-3A41D7C0B6E2}"
  #define AppGuidKey "{8E6C2B43-5D7A-4C1E-9F2B-3A41D7C0B6E2}"
  #define OutName "TimoshaDesktop-Lite-Setup"
#else
  #define AppName "Timosha Desktop"
  #define OldName "TimoshaDesktop"
  #define ExeName "TimoshaDesktop.exe"
  #define AppKey "TimoshaDesktop"
  #define AppGuid "{{5B1F9D27-3C84-4E6A-A1D5-7F20C9E4B813}"
  #define AppGuidKey "{5B1F9D27-3C84-4E6A-A1D5-7F20C9E4B813}"
  #define OutName "TimoshaDesktop-Setup"
#endif
#define UninstKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\" + AppGuidKey + "_is1"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
; 2.26.5: после установки Windows перечитывает значки — новая иконка видна сразу
ChangesAssociations=yes
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} — установщик
VersionInfoProductName={#AppName}
AppPublisher=Тимоша
AppComments=Настольный помощник Тимоша
DefaultDirName={autopf}\{#AppKey}
DisableDirPage=auto
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
PrivilegesRequired=admin
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename={#OutName}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#ExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
WizardImageFile=wizard100.bmp,wizard200.bmp
WizardSmallImageFile=small100.bmp,small200.bmp
Compression=lzma2/ultra
SolidCompression=yes
CloseApplications=force
RestartApplications=no
MinVersion=10.0
ShowLanguageDialog=no

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
ru.FinishedHeadingLabel=Тимоша установлен!
ru.FinishedLabel=[name] установлен на компьютер. Его можно запустить значком в меню «Пуск» или на рабочем столе.
ru.FinishedLabelNoIcons=[name] установлен на компьютер.

[Tasks]
Name: "desktopicon"; Description: "Создать значок на рабочем столе"; GroupDescription: "Дополнительно:"
Name: "autostart"; Description: "Запускать вместе с Windows"; GroupDescription: "Дополнительно:"; Flags: unchecked

[InstallDelete]
; старые файлы прошлой сборки, чтобы не смешались с новыми
Type: filesandordirs; Name: "{app}\_internal"
; 2.26.6: имя стало с пробелом («Timosha Desktop») — убираем старые ярлыки без пробела
Type: files; Name: "{autoprograms}\{#OldName}.lnk"
Type: files; Name: "{autodesktop}\{#OldName}.lnk"

[Files]
Source: "..\dist\{#AppKey}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; 2.26.6: AppUserModelID совпадает с тем, что ставит программа, — уведомления подписаны «Timosha Desktop» с иконкой
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppKey}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppKey}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#AppKey}"; ValueData: """{app}\{#ExeName}"""; Tasks: autostart

[Run]
Filename: "{app}\{#ExeName}"; Description: "Запустить Тимошу"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#ExeName} /F"; Flags: runhidden; RunOnceId: "StopTimosha"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
var
  ModePage: TInputOptionWizardPage;
  InstalledVer: String;        { версия, которая уже стоит (в Program Files) }
  OldUserUninst: String;       { старая установка «для меня» (2.3 и раньше) }
  OldRunValue: String;
  HadAutostart: Boolean;
  DeleteData: Boolean;
  RemoveIdx: Integer;
  Quitting: Boolean;

{ --- сравнение версий «2.10» > «2.9» --- }
function NextNum(var S: String): Integer;
var P: Integer;
begin
  P := Pos('.', S);
  if P = 0 then begin
    Result := StrToIntDef(S, 0); S := '';
  end else begin
    Result := StrToIntDef(Copy(S, 1, P - 1), 0); Delete(S, 1, P);
  end;
end;

function CompareVer(A, B: String): Integer;
var X, Y, I: Integer;
begin
  Result := 0;
  for I := 1 to 4 do begin
    X := NextNum(A); Y := NextNum(B);
    if X > Y then begin Result := 1; exit; end;
    if X < Y then begin Result := -1; exit; end;
  end;
end;

function UninstallerOf(Root: Integer): String;
begin
  Result := '';
  if RegQueryStringValue(Root, '{#UninstKey}', 'UninstallString', Result) then
    Result := RemoveQuotes(Result)
  else
    Result := '';
end;

procedure StopTimosha;
var Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#ExeName} /F', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(400);
end;

function InitializeSetup(): Boolean;
var Ans: Integer;
begin
  Result := True;
  InstalledVer := '';
  RegQueryStringValue(HKLM, '{#UninstKey}', 'DisplayVersion', InstalledVer);
  OldUserUninst := UninstallerOf(HKCU);
  HadAutostart := RegQueryStringValue(HKCU, '{#RunKey}', '{#AppKey}', OldRunValue);
  if (InstalledVer <> '') and (CompareVer(InstalledVer, '{#AppVersion}') > 0) and not WizardSilent() then begin
    Ans := MsgBox('На компьютере уже стоит более новый Тимоша — версия ' + InstalledVer + '.' + #13#10 +
                  'Этот установщик — версии {#AppVersion}.' + #13#10#13#10 +
                  'Всё равно продолжить? Настройки и память не пропадут.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2);
    Result := Ans = IDYES;
  end;
end;

procedure InitializeWizard();
var Same: Boolean;
begin
  if InstalledVer = '' then exit;
  Same := CompareVer(InstalledVer, '{#AppVersion}') = 0;
  ModePage := CreateInputOptionPage(wpWelcome, 'Тимоша уже установлен',
    'Сейчас стоит версия ' + InstalledVer + '. Что сделать?',
    'Настройки, напоминалки и память Тимоши при обновлении и восстановлении остаются на месте.',
    True, False);
  if Same then begin
    ModePage.Add('Восстановить — переустановить, если что-то сломалось');
    RemoveIdx := 1;
  end else begin
    if CompareVer(InstalledVer, '{#AppVersion}') < 0 then
      ModePage.Add('Обновить до версии {#AppVersion}')
    else
      ModePage.Add('Поставить версию {#AppVersion} вместо более новой ' + InstalledVer);
    ModePage.Add('Восстановить — переустановить начисто');
    RemoveIdx := 2;
  end;
  ModePage.Add('Удалить Тимошу с компьютера');
  ModePage.SelectedValueIndex := 0;
end;

procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  if Quitting then Confirm := False;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  { при обновлении папку не спрашиваем — ставим туда же }
  if (PageID = wpSelectDir) and (InstalledVer <> '') then Result := True;
end;

procedure ExitProcess(uExitCode: UINT); external 'ExitProcess@kernel32.dll stdcall';

function NextButtonClick(CurPageID: Integer): Boolean;
var Uninst: String; Code: Integer;
begin
  Result := True;
  if (ModePage <> nil) and (CurPageID = ModePage.ID) and (ModePage.SelectedValueIndex = RemoveIdx) then begin
    { «Удалить»: запускаем удаление и сразу закрываемся сами — ничего не ждём, ничего не висит }
    Uninst := UninstallerOf(HKLM);
    if Uninst <> '' then
      ShellExec('open', Uninst, '', '', SW_SHOW, ewNoWait, Code);
    Quitting := True;
    ExitProcess(0);
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  Result := '';
  StopTimosha;
  { старая установка «только для меня»: удаляем тихо, настройки она не трогает }
  if OldUserUninst <> '' then begin
    if FileExists(OldUserUninst) then
      Exec(OldUserUninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
    RegDeleteKeyIncludingSubkeys(HKCU, '{#UninstKey}');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var Code: Integer;
begin
  if CurStep = ssPostInstall then begin
    { обновили иконку — просим Windows забыть старый значок ярлыка }
    Exec(ExpandConstant('{sys}\ie4uinit.exe'), '-show', '', SW_HIDE, ewNoWait, Code);
    { автозапуск был включён (самим Тимошей или старым установщиком) — ведём его на новое место }
    if HadAutostart or WizardIsTaskSelected('autostart') then
      RegWriteStringValue(HKCU, '{#RunKey}', '{#AppKey}', '"' + ExpandConstant('{app}\{#ExeName}') + '"');
  end;
end;

{ ---------- удаление ---------- }
function InitializeUninstall(): Boolean;
begin
  Result := True;
  DeleteData := False;
  if not UninstallSilent() then
    { понятный выбор с подписанными кнопками; по умолчанию — сохранить }
    DeleteData := TaskDialogMsgBox('Что сделать с настройками Тимоши?',
                    'Настройки, стиль, напоминалки, память о тебе и ключик для чата.' + #13#10#13#10 +
                    'Если сохранить — после новой установки Тимоша всё вспомнит.',
                    mbConfirmation, MB_YESNO, ['Сохранить настройки', 'Удалить всё'], 0) = IDNO;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then begin
    { автозапуск мог включить и сам Тимоша в настройках — убираем его в любом случае }
    RegDeleteValue(HKEY_CURRENT_USER, '{#RunKey}', '{#AppKey}');
    if DeleteData then begin
      RegDeleteKeyIncludingSubkeys(HKEY_CURRENT_USER, 'Software\{#AppKey}');
#ifdef LITE
      DeleteFile(ExpandConstant('{userappdata}\TimoshaDesktop-Lite\notes.json'));
      { папку с памятью и журналом Lite делит с полной версией — трогаем, только если полной нет }
      if not RegKeyExists(HKLM, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{5B1F9D27-3C84-4E6A-A1D5-7F20C9E4B813}_is1') then
        DelTree(ExpandConstant('{userappdata}\TimoshaDesktop'), True, True, True);
#else
      DelTree(ExpandConstant('{userappdata}\TimoshaDesktop'), True, True, True);
#endif
    end;
  end;
end;
