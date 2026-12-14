; Установщик Тимоши (Inno Setup 6). Собирается из «Собрать TimoshaDesktop.bat».
; Полная версия:  ISCC timosha.iss        Lite:  ISCC /DLITE timosha.iss
;
#ifndef Payload
  #define Payload "..\dist"
#endif
#define AppVersion "3.2"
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
DisableDirPage=no
UsePreviousAppDir=yes
AllowRootDirectory=no
AllowUNCPath=no
DirExistsWarning=no
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
PrivilegesRequired=admin
UninstallLogMode=overwrite
AllowCancelDuringInstall=yes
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
DiskSpanning=no
CloseApplications=yes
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

[Files]
Source: "{#Payload}\{#AppKey}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: BackupFile

[Icons]
; 2.26.6: AppUserModelID совпадает с тем, что ставит программа, — уведомления подписаны «Timosha Desktop» с иконкой
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppKey}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; AppUserModelID: "{#AppKey}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeName}"; Description: "Запустить Тимошу"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
var
  ModePage: TInputOptionWizardPage;
  InstalledVer: String;        { версия, которая уже стоит (в Program Files) }
  Backups: TStringList;
  TasksReady: Boolean;
  Committed, HadAutostart: Boolean;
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


function ClosePlayer: Boolean;
var W: HWND; I: Integer; Title: String;
begin
  Title := 'Timosha.Setup.' + ExpandConstant('{app}\{#ExeName}');
  W := FindWindowByWindowName(Title);
  if W <> 0 then begin
    PostMessage(W, $0010, 0, 0);
    for I := 1 to 120 do begin
      Sleep(100);
      if FindWindowByWindowName(Title) = 0 then break;
    end;
  end;
  Result := FindWindowByWindowName(Title) = 0;
end;

function UserRun(Args: String): Boolean;
var Code: Integer;
begin
  Result := ExecAsOriginalUser(ExpandConstant('{sys}\reg.exe'), Args, '',
    SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

function RunEnabled: Boolean;
begin
  Result := UserRun('query "HKCU\{#RunKey}" /v "{#AppKey}"');
end;

function InitializeSetup(): Boolean;
var Ans: Integer;
begin
  Result := True;
  InstalledVer := '';
  RegQueryStringValue(HKLM, '{#UninstKey}', 'DisplayVersion', InstalledVer);
  if (InstalledVer <> '') and (CompareVer(InstalledVer, '{#AppVersion}') > 0) then begin
    if WizardSilent() then begin Result := False; exit; end;
    Ans := MsgBox('На компьютере уже стоит более новый Тимоша — версия ' + InstalledVer + '.' + #13#10 +
                  'Этот установщик — версии {#AppVersion}.' + #13#10#13#10 +
                  'Всё равно продолжить? Настройки и память не пропадут.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2);
    Result := Ans = IDYES;
  end;
end;

procedure InitializeWizard();
var Same: Boolean;
begin
  Backups := TStringList.Create;
  HadAutostart := RunEnabled;
  if RegKeyExists(HKCU, '{#UninstKey}') and not WizardSilent() then
    MsgBox('Обнаружена старая установка для одного пользователя. После проверки новой версии удалите старую через параметры Windows, сохранив данные.', mbInformation, MB_OK);
  if InstalledVer = '' then exit;
  Same := CompareVer(InstalledVer, '{#AppVersion}') = 0;
  ModePage := CreateInputOptionPage(wpWelcome, 'Тимоша уже установлен',
    'Сейчас стоит версия ' + InstalledVer + '. Что сделать?',
    'Папка установки: ' + WizardDirValue + #13#10 + 'Для переноса удалите программу с сохранением настроек и установите заново.',
    True, False);
  if Same then begin
    ModePage.Add('Восстановить — переустановить, если что-то сломалось');
    RemoveIdx := 1;
  end else begin
    if CompareVer(InstalledVer, '{#AppVersion}') < 0 then
      ModePage.Add('Обновить до версии {#AppVersion}')
    else
      ModePage.Add('Поставить версию {#AppVersion} вместо более новой ' + InstalledVer);
    RemoveIdx := 1;
  end;
  ModePage.Add('Удалить Тимошу с компьютера');
  ModePage.SelectedValueIndex := 0;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpSelectTasks) and not TasksReady then begin
    TasksReady := True;
    if (ExpandConstant('{param:TASKS|}') = '') and (ExpandConstant('{param:MERGETASKS|}') = '') then begin
      if HadAutostart then WizardSelectTasks('autostart')
      else WizardSelectTasks('!autostart');
    end;
  end;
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

function GetFileAttributes(Path: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function CheckDestination(Dir: String): String;
var Registered, Parent: String; F: TFindRec;
begin
  Dir := RemoveBackslashUnlessRoot(Dir);
  Result := 'Укажите отдельную папку на локальном диске, например D:\Apps\{#AppKey}.';
  if (Length(Dir) <= 3) or (Copy(Dir, 2, 2) <> ':\') then exit;
  Parent := Dir;
  while Length(Parent) > 3 do begin
    if FileExists(Parent) then exit;
    if DirExists(Parent) and ((GetFileAttributes(Parent) and $400) <> 0) then begin
      Result := 'Путь содержит ссылку на другую папку. Выберите прямой путь.';
      exit;
    end;
    Parent := ExtractFileDir(Parent);
  end;
  if InstalledVer <> '' then begin
    Result := 'Обновление выполняется в прежней папке. Для переноса удалите программу с сохранением настроек и установите заново.';
    if not RegQueryStringValue(HKLM, '{#UninstKey}', 'InstallLocation', Registered) or
      (CompareText(Dir, RemoveBackslashUnlessRoot(Registered)) <> 0) then exit;
  end else if DirExists(Dir) then begin
    Result := 'Не удалось проверить содержимое папки. Выберите другую папку.';
    if not FindFirst(AddBackslash(Dir) + '*', F) then exit;
    try
      repeat
        if (F.Name <> '.') and (F.Name <> '..') then begin
          Result := 'Эта папка уже занята. Выберите новую или пустую папку для {#AppName}.';
          exit;
        end;
      until not FindNext(F);
    finally
      FindClose(F);
    end;
  end;
  Result := '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := CheckDestination(ExpandConstant('{app}'));
  if Result <> '' then exit;
  if not ClosePlayer then Result := 'Закройте Тимошу через трей и повторите установку.';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var Uninst, Reason: String; Code: Integer;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and not WizardSilent() then begin
    Reason := CheckDestination(WizardDirValue);
    if Reason <> '' then begin
      MsgBox(Reason, mbError, MB_OK);
      Result := False;
      exit;
    end;
  end;
  if (ModePage <> nil) and (CurPageID = ModePage.ID) and (ModePage.SelectedValueIndex = RemoveIdx) then begin
    { «Удалить»: запускаем удаление и сразу закрываемся сами — ничего не ждём, ничего не висит }
    Uninst := UninstallerOf(HKLM);
    if (Uninst <> '') and FileExists(Uninst) and
       ShellExec('open', Uninst, '', '', SW_SHOW, ewNoWait, Code) then begin
      Quitting := True;
      WizardForm.Close;
    end else MsgBox('Не удалось запустить удаление.', mbError, MB_OK);
    Result := False;
  end;
end;


procedure BackupFile;
var Dest, Backup, Parent: String;
begin
  Dest := ExpandConstant(CurrentFilename);
  Parent := Dest;
  while Length(Parent) >= Length(ExpandConstant('{app}')) do begin
    if (FileExists(Parent) or DirExists(Parent)) and ((GetFileAttributes(Parent) and $400) <> 0) then
      RaiseException('Нельзя обновлять файлы по ссылке ' + Parent);
    Parent := ExtractFileDir(Parent);
  end;
  if not FileExists(Dest) then exit;
  Backup := ExpandConstant('{tmp}\previous-') + IntToStr(Backups.Count);
  if not CopyFile(Dest, Backup, True) then
    RaiseException('Не удалось сохранить прежнюю версию файла ' + Dest);
  Backups.Add(Dest);
end;

procedure DeinitializeSetup();
var I: Integer; Backup, Dest: String;
begin
  if Backups = nil then exit;
  if not Committed then
    for I := Backups.Count - 1 downto 0 do begin
      Dest := Backups[I];
      Backup := ExpandConstant('{tmp}\previous-') + IntToStr(I);
      if not ForceDirectories(ExtractFileDir(Dest)) or not CopyFile(Backup, Dest, False) then
        SuppressibleMsgBox('Не удалось восстановить ' + Dest + '. Повторите установку.', mbError, MB_OK, IDOK);
    end;
  Backups.Free;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var Code: Integer; Ok, Enabled: Boolean;
begin
  if CurStep <> ssPostInstall then exit;
  Committed := True;
  Enabled := WizardIsTaskSelected('autostart');
  if WizardSilent() and (ExpandConstant('{param:TASKS|}') = '') and
     (ExpandConstant('{param:MERGETASKS|}') = '') then Enabled := HadAutostart;
  Ok := True;
  if Enabled then
    Ok := UserRun('add "HKCU\{#RunKey}" /v "{#AppKey}" /t REG_SZ /d "\"' +
      ExpandConstant('{app}\{#ExeName}') + '\"" /f')
  else if HadAutostart then
    Ok := UserRun('delete "HKCU\{#RunKey}" /v "{#AppKey}" /f');
  if not Ok or (Enabled <> RunEnabled) then
    SuppressibleMsgBox('Проверьте автозапуск в общих настройках Тимоши.', mbInformation, MB_OK, IDOK);
  Exec(ExpandConstant('{sys}\ie4uinit.exe'), '-show', '', SW_HIDE, ewNoWait, Code);
end;

function InitializeUninstall(): Boolean;
begin
  Result := ClosePlayer;
  if not Result then begin
    SuppressibleMsgBox('Закройте Тимошу через трей и повторите удаление.', mbError, MB_OK, IDOK);
    exit;
  end;
  DeleteData := False;
  if not UninstallSilent() then
    DeleteData := TaskDialogMsgBox('Что сделать с данными {#AppName}?',
      'Настройки, заметки и напоминания профиля ' + GetUserNameString + '.' + #13#10 +
      'Пользовательские картинки и музыка сохранятся.',
      mbConfirmation, MB_YESNO, ['Сохранить настройки', 'Удалить данные'], 0) = IDNO;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var D, LogName: String;
begin
  if CurUninstallStep <> usPostUninstall then exit;
  RegDeleteValue(HKCU, '{#RunKey}', '{#AppKey}');
  if not DeleteData then exit;
  if (GetFileAttributes(ExpandConstant('{userappdata}\{#AppKey}')) and $400) <> 0 then begin
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\{#AppKey}');
    exit;
  end;
  RegDeleteKeyIncludingSubkeys(HKCU, 'Software\{#AppKey}');
  D := ExpandConstant('{userappdata}\{#AppKey}\');
  DeleteFile(D + 'notes.json');
#ifdef LITE
  LogName := 'timosha-lite.log';
  DeleteFile(D + 'running-lite.flag');
#else
  LogName := 'timosha.log';
  DeleteFile(D + 'running.flag');
  DeleteFile(D + 'russian_trusted_root_ca.pem');
#endif
  DeleteFile(D + LogName);
  DeleteFile(D + LogName + '.old');
end;
