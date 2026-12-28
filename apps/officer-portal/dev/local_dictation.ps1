$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$language = $env:SAMADHAN_DICTATION_LANGUAGE
$recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
    Where-Object { $_.Culture.TwoLetterISOLanguageName -eq $language } |
    Select-Object -First 1
if (!$recognizer) { exit 3 }
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($recognizer)
$wave = [IO.MemoryStream]::new()
try {
    [Console]::OpenStandardInput().CopyTo($wave)
    $wave.Position = 0
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $engine.SetInputToWaveStream($wave)
    $result = $engine.Recognize()
    if ($null -ne $result) { [Console]::Write($result.Text) }
} finally {
    $engine.Dispose()
    $wave.Dispose()
}
