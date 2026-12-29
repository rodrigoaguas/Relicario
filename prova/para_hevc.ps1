# Converte um MP4 em HEVC com AAC pelo conversor do Windows. O Qt toca HEVC, mas nao o gera.
param([Parameter(Mandatory)][string]$origem, [Parameter(Mandatory)][string]$destino)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Media.Transcoding.MediaTranscoder, Windows.Media.Transcoding, ContentType = WindowsRuntime]
[void][Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType = WindowsRuntime]
$metodos = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$comResultado = $metodos | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }
$comProgresso = $metodos | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncActionWithProgress`1' }
function Esperar($operacao, $tipo) { $t = $comResultado.MakeGenericMethod($tipo).Invoke($null, @($operacao)); $t.Wait(); $t.Result }
$pasta = Esperar ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync((Split-Path $destino))) ([Windows.Storage.StorageFolder])
$entrada = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($origem)) ([Windows.Storage.StorageFile])
$saida = Esperar ($pasta.CreateFileAsync((Split-Path $destino -Leaf), 'ReplaceExisting')) ([Windows.Storage.StorageFile])
$perfil = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateHevc('HD1080p')
$preparo = Esperar ([Windows.Media.Transcoding.MediaTranscoder]::new().PrepareFileTranscodeAsync($entrada, $saida, $perfil)) ([Windows.Media.Transcoding.PrepareTranscodeResult])
if (-not $preparo.CanTranscode) { throw "O Windows nao converte para HEVC: $($preparo.FailureReason)" }
$comProgresso.MakeGenericMethod([double]).Invoke($null, @($preparo.TranscodeAsync())).Wait()
