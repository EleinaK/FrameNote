Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!define APPKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\FrameNote"
Name "FrameNote 4.2"
OutFile "@OUTPUT@"
InstallDir "$LOCALAPPDATA\Programs\FrameNote"
RequestExecutionLevel user
SetCompressor zlib
SetCompress off
CRCCheck on
ShowInstDetails show
ShowUninstDetails show
BrandingText "FrameNote   /   4.2.0"
VIProductVersion "4.2.0.0"
VIAddVersionKey "ProductName" "FrameNote"
VIAddVersionKey "ProductVersion" "4.2.0"
VIAddVersionKey "FileVersion" "4.2.0"
VIAddVersionKey "FileDescription" "FrameNote 4.2 offline setup (Windows x64)"
VIAddVersionKey "LegalCopyright" "FrameNote contributors"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "安装 FrameNote 4.2"
!define MUI_WELCOMEPAGE_TEXT "离线解析课程与会议录屏，生成有时间依据的笔记。$\r$\n$\r$\n安装包已包含语音、检索和总结模型。请先关闭正在运行的 FrameNote，并预留至少 2 GB 空间。$\r$\n$\r$\n仅为当前 Windows 用户安装。安装位置为$\r$\n$INSTDIR"
!insertmacro MUI_PAGE_WELCOME
!define MUI_COMPONENTSPAGE_NODESC
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\FrameNote42.exe"
!define MUI_FINISHPAGE_RUN_TEXT "启动 FrameNote"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!define MUI_UNCONFIRMPAGE_TEXT_TOP "卸载 FrameNote 程序与模型。视频历史和笔记将保留在当前用户的本地数据目录。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "需要 64 位 Windows。" /SD IDOK
    Abort
  ${EndIf}
  SetShellVarContext current
FunctionEnd
Section "FrameNote 主程序与离线模型" Core
  SectionIn RO
  SetOverwrite on
@INSTALL@
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\FrameNote.lnk" "$INSTDIR\FrameNote42.exe"
  WriteRegStr HKCU "${APPKEY}" "DisplayName" "FrameNote 4.2"
  WriteRegStr HKCU "${APPKEY}" "DisplayVersion" "4.2.0"
  WriteRegStr HKCU "${APPKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${APPKEY}" "DisplayIcon" "$INSTDIR\FrameNote42.exe"
  WriteRegStr HKCU "${APPKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${APPKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${APPKEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${APPKEY}" "EstimatedSize" @KIB@
SectionEnd
Section /o "创建桌面快捷方式"
  CreateShortcut "$DESKTOP\FrameNote.lnk" "$INSTDIR\FrameNote42.exe"
  WriteRegDWORD HKCU "${APPKEY}" "DesktopLink" 1
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  ReadRegDWORD $0 HKCU "${APPKEY}" "DesktopLink"
  ${If} $0 == 1
    Delete "$DESKTOP\FrameNote.lnk"
  ${EndIf}
  Delete "$SMPROGRAMS\FrameNote.lnk"
@REMOVE@
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${APPKEY}"
SectionEnd

