// Redimensiona fotos grandes do celular antes de enviar ao tutor, economizando upload e tokens.
export async function prepararImagem(arquivo: File, maxLado = 1600, qualidade = 0.85): Promise<File> {
  if (typeof document === 'undefined' || typeof createImageBitmap !== 'function') return arquivo
  try {
    const bitmap = await createImageBitmap(arquivo)
    const maior = Math.max(bitmap.width, bitmap.height)
    if (!maior || (maior <= maxLado && arquivo.size <= 1_500_000)) {
      bitmap.close?.()
      return arquivo
    }
    const escala = Math.min(1, maxLado / maior)
    const largura = Math.max(1, Math.round(bitmap.width * escala))
    const altura = Math.max(1, Math.round(bitmap.height * escala))
    const canvas = document.createElement('canvas')
    canvas.width = largura
    canvas.height = altura
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      bitmap.close?.()
      return arquivo
    }
    ctx.drawImage(bitmap, 0, 0, largura, altura)
    bitmap.close?.()
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', qualidade))
    if (!blob || (maior <= maxLado && blob.size >= arquivo.size)) return arquivo
    const base = arquivo.name.replace(/\.[^.]+$/, '') || 'foto'
    return new File([blob], `${base}.jpg`, { type: 'image/jpeg' })
  } catch {
    return arquivo
  }
}
