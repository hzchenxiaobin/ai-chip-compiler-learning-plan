	.text
	.file	"LLVMDialectModule"
	.globl	main_kernel                     // -- Begin function main_kernel
	.p2align	2
	.type	main_kernel,@function
main_kernel:                            // @main_kernel
	.cfi_startproc
// %bb.0:
	str	x30, [sp, #-16]!                // 8-byte Folded Spill
	.cfi_def_cfa_offset 16
	.cfi_offset w30, -16
	mov	w0, #48                         // =0x30
	bl	malloc
	mov	x2, xzr
	mov	w3, #4                          // =0x4
	mov	x1, x0
	mov	w4, #3                          // =0x3
	mov	w5, #3                          // =0x3
	mov	w6, #1                          // =0x1
	ldr	x30, [sp], #16                  // 8-byte Folded Reload
	ret
.Lfunc_end0:
	.size	main_kernel, .Lfunc_end0-main_kernel
	.cfi_endproc
                                        // -- End function
	.globl	_mlir_ciface_main_kernel        // -- Begin function _mlir_ciface_main_kernel
	.p2align	2
	.type	_mlir_ciface_main_kernel,@function
_mlir_ciface_main_kernel:               // @_mlir_ciface_main_kernel
	.cfi_startproc
// %bb.0:
	sub	sp, sp, #112
	stp	x30, x19, [sp, #96]             // 16-byte Folded Spill
	.cfi_def_cfa_offset 112
	.cfi_offset w19, -8
	.cfi_offset w30, -16
	ldp	x8, x4, [x1, #24]
	mov	x19, x0
	ldp	x10, x9, [x1, #8]
	ldr	x11, [x1]
	ldp	x5, x6, [x1, #40]
	ldr	x7, [x2]
	mov	x0, x11
	ldur	q0, [x2, #8]
	ldur	q1, [x2, #24]
	mov	x1, x10
	ldr	x14, [x3, #32]
	ldp	x12, x13, [x2, #40]
	mov	x2, x9
	ldp	q2, q3, [x3]
	mov	x3, x8
	str	x14, [sp, #80]
	stp	x12, x13, [sp, #32]
	stp	q0, q1, [sp]
	stp	q2, q3, [sp, #48]
	bl	main_kernel
	stp	x0, x1, [x19]
	stp	x2, x3, [x19, #16]
	stp	x4, x5, [x19, #32]
	str	x6, [x19, #48]
	ldp	x30, x19, [sp, #96]             // 16-byte Folded Reload
	add	sp, sp, #112
	ret
.Lfunc_end1:
	.size	_mlir_ciface_main_kernel, .Lfunc_end1-_mlir_ciface_main_kernel
	.cfi_endproc
                                        // -- End function
	.section	".note.GNU-stack","",@progbits
