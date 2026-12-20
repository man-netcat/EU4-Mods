	.text

/* Assembly stubs for CFlagTexturemap methods (this=%rdi texmap, %esi=tagIdx).
   The render stubs use results from flags.cpp to return a standalone
   texture, UV or dimensions, or delegate to the guarded native atlas.
   PUSHALL uses 11 pushes (88 bytes) to align rsp to 16 bytes at calls.
   POPALL leaves the condition flags set by the guard result test. */

.macro PUSHALL
	push %rax
	push %rcx
	push %rdx
	push %rdi
	push %rsi
	push %r8
	push %r9
	push %r10
	push %r11
	push %rbx
	push %r12
.endm

.macro POPALL
	pop %r12
	pop %rbx
	pop %r11
	pop %r10
	pop %r9
	pop %r8
	pop %rsi
	pop %rdi
	pop %rdx
	pop %rcx
	pop %rax
.endm

/* ---- GetTexture: return the standalone texture if resolved ---- */
	.globl dynstub_GetTexture
	.type dynstub_GetTexture, @function
dynstub_GetTexture:
	PUSHALL
	mov 88(%rsp), %rdx
	call dynflag_getTexture
	POPALL
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 8(%rax), %rax
	test %rax, %rax
	jnz 3f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 16(%rax), %eax
	test %eax, %eax
	js 2f
	mov %eax, %esi
2:
	PUSHALL
	call dynflag_arr30Ok
	test %eax, %eax
	POPALL
	jz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 56(%rax), %rax
	jmp *%rax
6:
	xor %eax, %eax
	ret
3:
	ret

/* ---- GetFlag: custom -> xmm0 = (0,0) floats from helper packed ret ---- */
	.globl dynstub_GetFlag
	.type dynstub_GetFlag, @function
dynstub_GetFlag:
	PUSHALL
	mov 88(%rsp), %rdx
	call dynflag_getFlagPacked
	POPALL
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 24(%rax), %rax
	mov %rax, %rcx
	shr $63, %rcx
	jz 4f
	movq %rax, %xmm0
	ret
4:
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 16(%rax), %eax
	test %eax, %eax
	js 2f
	mov %eax, %esi
2:
	PUSHALL
	call dynflag_arr30Ok
	test %eax, %eax
	POPALL
	jz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 32(%rax), %rax
	jmp *%rax
6:
	pxor %xmm0, %xmm0
	ret

/* ---- GetMatrixDimensions: custom -> packed (1,1) ---- */
	.globl dynstub_GetMatrixDimensions
	.type dynstub_GetMatrixDimensions, @function
dynstub_GetMatrixDimensions:
	PUSHALL
	mov 88(%rsp), %rdx
	call dynflag_getTexture
	POPALL
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 8(%rax), %rax
	test %rax, %rax
	jz 5f
	movabs $0x100000001, %rax
	ret
5:
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 16(%rax), %eax
	test %eax, %eax
	js 2f
	mov %eax, %esi
2:
	PUSHALL
	call dynflag_arr30Ok
	test %eax, %eax
	POPALL
	jz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 48(%rax), %rax
	jmp *%rax
6:
	movabs $0x100000001, %rax
	ret

/* ---- HasFlag: use the native atlas presence check first ---- */
	.globl dynstub_HasFlag
	.type dynstub_HasFlag, @function
dynstub_HasFlag:
	jmp dynflag_hasFlag@PLT

/* ---- TagIndexToTextureIndex: only the guarded native atlas index ---- */
	.globl dynstub_TagIndexToTextureIndex
	.type dynstub_TagIndexToTextureIndex, @function
dynstub_TagIndexToTextureIndex:
	PUSHALL
	call dynflag_tagIndexGuard
	test %eax, %eax
	POPALL
	jnz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 40(%rax), %rax
	jmp *%rax
6:
	xor %eax, %eax
	ret

	.section .note.GNU-stack,"",@progbits
