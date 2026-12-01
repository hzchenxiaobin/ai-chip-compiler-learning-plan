module {
  func.func @kernel_tiled(%arg0: memref<4x6xf32, strided<[6, 1]>>, %arg1: memref<6x3xf32, strided<[3, 1]>>) -> memref<4x3xf32> attributes {llvm.emit_c_interface} {
    %cst = arith.constant 0.000000e+00 : f32
    %c2 = arith.constant 2 : index
    %c6 = arith.constant 6 : index
    %c3 = arith.constant 3 : index
    %c4 = arith.constant 4 : index
    %c1 = arith.constant 1 : index
    %c0 = arith.constant 0 : index
    %alloc = memref.alloc() : memref<4x3xf32>
    cf.br ^bb1(%c0 : index)
  ^bb1(%0: index):  // 2 preds: ^bb0, ^bb17
    %1 = arith.cmpi slt, %0, %c4 : index
    cf.cond_br %1, ^bb2, ^bb18
  ^bb2:  // pred: ^bb1
    cf.br ^bb3(%c0 : index)
  ^bb3(%2: index):  // 2 preds: ^bb2, ^bb16
    %3 = arith.cmpi slt, %2, %c3 : index
    cf.cond_br %3, ^bb4, ^bb17
  ^bb4:  // pred: ^bb3
    cf.br ^bb5(%c0 : index)
  ^bb5(%4: index):  // 2 preds: ^bb4, ^bb15
    %5 = arith.cmpi slt, %4, %c6 : index
    cf.cond_br %5, ^bb6, ^bb16
  ^bb6:  // pred: ^bb5
    %6 = arith.addi %0, %c2 : index
    %7 = arith.minsi %6, %c4 : index
    %8 = arith.addi %2, %c2 : index
    %9 = arith.minsi %8, %c3 : index
    cf.br ^bb7(%0 : index)
  ^bb7(%10: index):  // 2 preds: ^bb6, ^bb14
    %11 = arith.cmpi slt, %10, %7 : index
    cf.cond_br %11, ^bb8, ^bb15
  ^bb8:  // pred: ^bb7
    cf.br ^bb9(%2 : index)
  ^bb9(%12: index):  // 2 preds: ^bb8, ^bb13
    %13 = arith.cmpi slt, %12, %9 : index
    cf.cond_br %13, ^bb10, ^bb14
  ^bb10:  // pred: ^bb9
    cf.br ^bb11(%c0, %cst : index, f32)
  ^bb11(%14: index, %15: f32):  // 2 preds: ^bb10, ^bb12
    %16 = arith.cmpi slt, %14, %c6 : index
    cf.cond_br %16, ^bb12, ^bb13
  ^bb12:  // pred: ^bb11
    %17 = memref.load %arg0[%10, %14] : memref<4x6xf32, strided<[6, 1]>>
    %18 = memref.load %arg1[%14, %12] : memref<6x3xf32, strided<[3, 1]>>
    %19 = arith.mulf %17, %18 : f32
    %20 = arith.addf %15, %19 : f32
    %21 = arith.addi %14, %c1 : index
    cf.br ^bb11(%21, %20 : index, f32)
  ^bb13:  // pred: ^bb11
    memref.store %15, %alloc[%10, %12] : memref<4x3xf32>
    %22 = arith.addi %12, %c1 : index
    cf.br ^bb9(%22 : index)
  ^bb14:  // pred: ^bb9
    %23 = arith.addi %10, %c1 : index
    cf.br ^bb7(%23 : index)
  ^bb15:  // pred: ^bb7
    %24 = arith.addi %4, %c3 : index
    cf.br ^bb5(%24 : index)
  ^bb16:  // pred: ^bb5
    %25 = arith.addi %2, %c2 : index
    cf.br ^bb3(%25 : index)
  ^bb17:  // pred: ^bb3
    %26 = arith.addi %0, %c2 : index
    cf.br ^bb1(%26 : index)
  ^bb18:  // pred: ^bb1
    return %alloc : memref<4x3xf32>
  }
}

