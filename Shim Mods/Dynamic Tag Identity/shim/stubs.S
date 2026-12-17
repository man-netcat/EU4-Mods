	.text

/* Assembly stubs for CFlagTexturemap methods (this=%rdi texmap, %esi=tagIdx).
   Helpers in dynname_core.cpp resolve the flag for a tag and set globals:
     runtime->stub.tex  - custom composed TextureGFX* or nullptr (via dynflag_runtimePtr)
     runtime->stub.fake - atlas slot index for shipped variant files, or -1
   Each stub: preserve regs, call helper, restore regs, then either return
   the custom result (in %rax/%xmm0) or tail-jump to the original function
   with %esi replaced by runtime->stub.fake when >= 0.
   Stack: entry rsp%16==8; 10 pushes (80) + sub $8 -> rsp%16==0 at call. */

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

/* ---- GetTexture: return custom texture from dynflag_g_tex if set ---- */
	.globl dynstub_GetTexture
	.type dynstub_GetTexture, @function
dynstub_GetTexture:
	PUSHALL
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
	POPALL
	test %eax, %eax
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
	POPALL
	test %eax, %eax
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
	POPALL
	test %eax, %eax
	jz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 48(%rax), %rax
	jmp *%rax
6:
	movabs $0x100000001, %rax
	ret

/* ---- HasFlag: custom -> true ---- */
	.globl dynstub_HasFlag
	.type dynstub_HasFlag, @function
dynstub_HasFlag:
	PUSHALL
	call dynflag_getTexture
	POPALL
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 8(%rax), %rax
	test %rax, %rax
	jz 5f
	mov $1, %eax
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
	call dynflag_arr0Ok
	POPALL
	test %eax, %eax
	jz 6f
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 64(%rax), %rax
	jmp *%rax
6:
	xor %eax, %eax
	ret

/* ---- TagIndexToTextureIndex: fakeIdx substitution only (legacy) ---- */
	.globl dynstub_TagIndexToTextureIndex
	.type dynstub_TagIndexToTextureIndex, @function
dynstub_TagIndexToTextureIndex:
	PUSHALL
	call dynflag_tagIndexGuard
	POPALL
	test %eax, %eax
	jnz 6f
	PUSHALL
	mov %esi, %edi
	call dynflag_resolve
	POPALL
	test %eax, %eax
	js 2f
	mov %eax, %esi
2:
	mov dynflag_runtimePtr@GOTPCREL(%rip), %rax
	mov (%rax), %rax
	mov 40(%rax), %rax
	jmp *%rax
6:
	xor %eax, %eax
	ret

	.section .note.GNU-stack,"",@progbits
