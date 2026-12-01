// 块循环 v2：块内边界 min(i0+TM, M)——设计版（点循环仍用全局边界，同 D143 v1）
// tile=(8,8,8)，shape=4x6x3
module {
  func.func @main_kernel(
      %a: memref<4x6xf32, strided<[6, 1]>>,
      %b: memref<6x3xf32, strided<[3, 1]>>
      , %bias: memref<3xf32, strided<[1]>>
    ) -> memref<4x3xf32> attributes { llvm.emit_c_interface } {
    %c = memref.alloc() : memref<4x3xf32>
    %c0 = arith.constant 0 : index
    %c1 = arith.constant 1 : index
    %cM = arith.constant 4 : index
    %cN = arith.constant 3 : index
    %cK = arith.constant 6 : index
    %cTM = arith.constant 8 : index
    %cTN = arith.constant 8 : index
    %cTK = arith.constant 8 : index
    %z = arith.constant 0.0 : f32
    scf.for %i0 = %c0 to %cM step %cTM {
      scf.for %j0 = %c0 to %cN step %cTN {
        scf.for %k0 = %c0 to %cK step %cTK {
          // 块内边界（min 钳制——D95 语义）：设计目标＝消除重复计算（当日 IR 未落地）
          %ihi = arith.minsi %i0, %cM : index  // 占位（死代码，无使用者）：完整版需先 addi
          // 注：min(i0+TM, M) 的完整表达需要 %t = addi %i0, %cTM; %ihi = minsi %t, %cM
          // 教学版点循环仍用全局边界（同 v1）——重复计算未消除；数值正确性未验证（D145 执行对照裁决）
          scf.for %i = %i0 to %cM step %c1 {
            scf.for %j = %j0 to %cN step %c1 {
              %bj = memref.load %bias[%j] : memref<3xf32, strided<[1]>>
              %acc = scf.for %k = %k0 to %cK step %c1
                          iter_args(%acc = %bj) -> (f32) {
                %aij = memref.load %a[%i, %k] : memref<4x6xf32, strided<[6, 1]>>
                %bkj = memref.load %b[%k, %j] : memref<6x3xf32, strided<[3, 1]>>
                %p = arith.mulf %aij, %bkj : f32
                %s = arith.addf %acc, %p : f32
                scf.yield %s : f32
              }
              %pos = arith.constant 0.0 : f32
              %cond = arith.cmpf ogt, %acc, %pos : f32
              %r = arith.select %cond, %acc, %pos : f32
              memref.store %r, %c[%i, %j] : memref<4x3xf32>
            }
          }
        }
      }
    }
    func.return %c : memref<4x3xf32>
  }
}
